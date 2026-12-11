#!/usr/bin/perl

use strict;
use warnings;
use Cwd qw(abs_path);
use Digest::SHA;
use File::Basename qw(dirname);
use File::Path qw(make_path);
use File::Temp qw(tempfile tempdir);
use Fcntl qw(SEEK_SET);

sub fail
{
    die "CUSTOM_SPLASH: $_[0]\n";
}

sub read_exact
{
    my ($fh, $length, $what) = @_;
    my $data = '';

    while (length($data) < $length)
    {
        my $read = read($fh, my $chunk, $length - length($data));
        fail("can't read $what: $!") unless defined $read;
        fail("truncated $what") if $read == 0;
        $data .= $chunk;
    }

    return $data;
}

sub hash_file
{
    my ($path) = @_;
    open my $fh, '<:raw', $path or fail("can't open '$path': $!");
    my $sha = Digest::SHA->new(256);
    $sha->addfile($fh);
    close $fh or fail("can't close '$path': $!");
    return $sha->hexdigest;
}

sub validate_bmp
{
    my ($path, $label) = @_;
    $label = $path unless defined $label;
    open my $fh, '<:raw', $path or fail("can't read '$label': $!");

    my $file_size = -s $fh;
    fail("can't determine size of '$label'") unless defined $file_size;
    fail("'$label' is too short to be a BMP") if $file_size < 54;

    my $file_header = read_exact($fh, 14, 'BMP file header');
    my ($signature, $declared_size, undef, undef, $pixel_offset) =
        unpack('a2VvvV', $file_header);
    fail("'$label' is not a BMP file") unless $signature eq 'BM';

    my $info_header = read_exact($fh, 40, 'BMP information header');
    my ($dib_size, $width, $height, $planes, $depth, $compression,
        $image_size, undef, undef, $colors_used) =
        unpack('VVVvvVVVVVV', $info_header);

    fail("'$label' uses an unsupported BMP header") if $dib_size < 40;
    fail("'$label' has a truncated BMP header")
        if $file_size < 14 + $dib_size;
    fail("'$label' must be exactly 138x46 or 138x110 pixels (got ${width}x${height})")
        unless $width == 138 && ($height == 46 || $height == 110);
    fail("'$label' has an invalid plane count") unless $planes == 1;

    my %supported_depth = map { $_ => 1 } (1, 4, 8, 16, 24, 32);
    fail("'$label' uses unsupported BMP depth $depth")
        unless $supported_depth{$depth};
    fail("'$label' uses unsupported BMP compression $compression")
        unless $compression == 0;

    my $palette_size = 0;
    if ($depth <= 8)
    {
        # bmp2rb reads indexed palettes immediately after a 40-byte info header.
        fail("'$label' uses an unsupported extended indexed BMP header")
            unless $dib_size == 40;
        $palette_size = $colors_used || (1 << $depth);
        fail("'$label' has an invalid BMP palette size")
            if $palette_size < 1 || $palette_size > (1 << $depth) ||
               $palette_size > 256;
        fail("'$label' has a truncated BMP palette")
            if $pixel_offset < 54 + 4 * $palette_size;
    }
    else
    {
        fail("'$label' has an invalid pixel-data offset")
            if $pixel_offset < 14 + $dib_size;
    }

    my $row_size = int(($width * $depth + 31) / 32) * 4;
    my $pixel_size = $row_size * $height;
    my $pixel_end = $pixel_offset + $pixel_size;
    fail("'$label' has truncated pixel data") if $pixel_end > $file_size;
    fail("'$label' declares a truncated BMP file")
        if $declared_size &&
           ($declared_size < $pixel_end || $declared_size > $file_size);
    fail("'$label' declares an invalid pixel-data size")
        if $image_size &&
           ($image_size < $pixel_size || $image_size > $file_size - $pixel_offset);

    if ($depth <= 8)
    {
        seek($fh, $pixel_offset, SEEK_SET)
            or fail("can't seek to pixel data in '$label': $!");

        for (1 .. $height)
        {
            my $row = read_exact($fh, $row_size, "BMP pixel row in '$label'");
            for my $column (0 .. $width - 1)
            {
                my $index;
                if ($depth == 8)
                {
                    $index = ord(substr($row, $column, 1));
                }
                elsif ($depth == 4)
                {
                    my $byte = ord(substr($row, int($column / 2), 1));
                    $index = ($byte >> ($column % 2 ? 0 : 4)) & 0x0f;
                }
                else
                {
                    my $byte = ord(substr($row, int($column / 8), 1));
                    $index = ($byte >> (7 - ($column % 8))) & 0x01;
                }

                fail("'$label' refers to a missing palette entry")
                    if $index >= $palette_size;
            }
        }
    }

    close $fh or fail("can't close '$label': $!");
}

sub write_atomic
{
    my ($path, $data) = @_;
    my $directory = dirname($path);
    make_path($directory) unless -d $directory;
    my ($fh, $temporary) = tempfile('.custom-splash-XXXXXX',
                                     DIR => $directory, UNLINK => 1);
    binmode $fh;
    print {$fh} $data or fail("can't write temporary file for '$path': $!");
    close $fh or fail("can't close temporary file for '$path': $!");
    rename($temporary, $path)
        or fail("can't replace '$path' with '$temporary': $!");
}

sub write_if_changed
{
    my ($path, $data) = @_;
    if (-f $path)
    {
        my $old = read_file($path);
        return if $old eq $data;
    }
    write_atomic($path, $data);
}

sub copy_to_temp
{
    my ($source, $destination) = @_;
    my $directory = dirname($destination);
    make_path($directory) unless -d $directory;
    my ($output, $temporary) = tempfile('.custom-splash-XXXXXX',
                                         DIR => $directory, UNLINK => 1);
    open my $input, '<:raw', $source
        or fail("can't reopen '$source': $!");
    binmode $output;
    my $sha = Digest::SHA->new(256);

    while (1)
    {
        my $read = read($input, my $buffer, 65536);
        fail("can't read '$source': $!") unless defined $read;
        last if $read == 0;
        $sha->add($buffer);
        print {$output} $buffer or fail("can't stage '$source': $!");
    }

    close $input or fail("can't close '$source': $!");
    close $output or fail("can't close staged '$source': $!");
    return ($temporary, $sha->hexdigest);
}

sub prepare
{
    my ($stock, $staged, $state) = @_;
    fail('prepare requires stock, staged, and state paths')
        unless defined $stock && defined $staged && defined $state;

    my $requested = defined $ENV{CUSTOM_SPLASH} ? $ENV{CUSTOM_SPLASH} : '';
    my $selected = length($requested) ? $requested : $stock;
    fail('the selected path contains a newline') if $selected =~ /[\r\n]/;

    my $resolved = abs_path($selected);
    fail("can't resolve selected image '$selected'") unless defined $resolved;
    fail("selected image '$resolved' is not a regular file") unless -f $resolved;

    my ($snapshot, $digest) = copy_to_temp($resolved, $staged);
    eval { validate_bmp($snapshot, $resolved); 1 } or do {
        my $error = $@;
        unlink $snapshot;
        die $error;
    };
    my $new_state = "$requested\n$resolved\n$digest\n";

    my $old_state = '';
    if (open my $old, '<:raw', $state)
    {
        local $/;
        $old_state = <$old> // '';
        close $old;
    }

    my $staged_digest = -f $staged ? hash_file($staged) : '';
    if ($old_state eq $new_state && $staged_digest eq $digest)
    {
        unlink $snapshot;
        return;
    }

    rename($snapshot, $staged)
        or fail("can't replace staged splash '$staged': $!");
    write_atomic($state, $new_state);
}

sub read_file
{
    my ($path) = @_;
    open my $fh, '<:raw', $path or fail("can't read generated file '$path': $!");
    local $/;
    my $contents = <$fh>;
    close $fh or fail("can't close generated file '$path': $!");
    return $contents;
}

sub convert
{
    my ($bmp2rb, $format, $input, $workdir, $header_dir, $output_c) = @_;
    fail('convert requires bmp2rb, format, input, workdir, header, and output paths')
        unless defined $output_c;

    make_path($workdir) unless -d $workdir;
    make_path($header_dir) unless -d $header_dir;
    my $temporary_dir = tempdir('convert-XXXXXXXX', DIR => $workdir,
                                CLEANUP => 1);
    my $temporary_headers = "$temporary_dir/headers";
    make_path($temporary_headers);
    my $temporary_c = "$temporary_dir/rockboxlogo.c";

    my $pid = fork();
    fail("can't start bmp2rb: $!") unless defined $pid;
    if ($pid == 0)
    {
        open STDOUT, '>:raw', $temporary_c
            or do { print STDERR "CUSTOM_SPLASH: can't create converter output: $!\n"; exit 126; };
        exec {$bmp2rb} $bmp2rb, '-f', $format, '-i', 'rockboxlogo', '-b',
            '-h', $temporary_headers, $input
            or do {
                print STDERR "CUSTOM_SPLASH: can't execute '$bmp2rb': $!\n";
                exit 127;
            };
    }

    waitpid($pid, 0);
    my $status = $?;
    if ($status != 0)
    {
        my $diagnostic = -f $temporary_c ? read_file($temporary_c) : '';
        $diagnostic =~ s/\s+$//;
        fail("bmp2rb failed for '$input'" .
             ($diagnostic ne '' ? ":\n$diagnostic" : ''));
    }

    my $header_path = "$temporary_headers/rockboxlogo.h";
    fail('bmp2rb did not generate the logo header') unless -s $header_path;
    my $header = read_file($header_path);
    my ($width) = $header =~ /^#define BMPWIDTH_rockboxlogo (\d+)\s*$/m;
    my ($height) = $header =~ /^#define BMPHEIGHT_rockboxlogo (\d+)\s*$/m;
    fail('bmp2rb generated unexpected logo dimensions')
        unless defined $width && defined $height && $width == 138 &&
               ($height == 46 || $height == 110);
    fail('bmp2rb did not preserve the logo initialization attributes')
        unless $header =~ /^extern const unsigned char rockboxlogo\[\] INITDATA_ATTR;$/m &&
               $header =~ /^extern const struct bitmap bm_rockboxlogo INITDATA_ATTR;$/m;

    my $c_source = read_file($temporary_c);
    my $replaced = $c_source =~
        s/^#include "[^"\n]*rockboxlogo\.h"\s*$/#include "rockboxlogo.h"/m;
    fail('bmp2rb generated an unexpected logo header include') unless $replaced;
    fail('bmp2rb did not preserve the logo bitmap identifier')
        unless $c_source =~ /^const unsigned char rockboxlogo\[\] = \{/m &&
               $c_source =~ /^const struct bitmap bm_rockboxlogo = \{/m;

    my ($pixels) = $c_source =~
        /const unsigned char rockboxlogo\[\] = \{(.*?)\n\};/s;
    fail('bmp2rb generated incomplete logo pixel data') unless defined $pixels;
    my $pixel_count = () = $pixels =~ /0x[0-9a-fA-F]{2}\s*,/g;
    my $expected_pixel_count = 35 * $height;
    fail("bmp2rb generated $pixel_count logo pixels; expected $expected_pixel_count")
        unless $pixel_count == $expected_pixel_count;

    write_if_changed($header_dir . '/rockboxlogo.h', $header);
    write_atomic($output_c, $c_source);
}

my $mode = shift @ARGV;
if (defined $mode && $mode eq 'prepare')
{
    prepare(@ARGV);
}
elsif (defined $mode && $mode eq 'convert')
{
    convert(@ARGV);
}
else
{
    fail('usage: custom_splash.pl prepare|convert ...');
}
