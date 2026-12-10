#             __________               __   ___.
#   Open      \______   \ ____   ____ |  | _\_ |__   _______  ___
#   Source     |       _//  _ \_/ ___\|  |/ /| __ \ /  _ \  \/  /
#   Jukebox    |    |   (  <_> )  \___|    < | \_\ (  <_> > <  <
#   Firmware   |____|_  /\____/ \___  >__|_ \|___  /\____/__/\_ \
#                     \/            \/     \/    \/            \/
#

BITMAPDIR = $(ROOTDIR)/apps/bitmaps
BMPINCDIR = $(BUILDDIR)/bitmaps

INCLUDES += -I$(BMPINCDIR)

# A custom splash is supported only by the iPod mini 2G firmware and simulator.
CUSTOM_SPLASH_SUPPORTED :=
ifeq ($(MODELNAME),ipodmini2g)
ifeq ($(findstring bootloader,$(APPSDIR)),)
ifeq ($(APP_TYPE),)
CUSTOM_SPLASH_SUPPORTED := yes
endif
ifeq ($(APP_TYPE),sdl-sim)
CUSTOM_SPLASH_SUPPORTED := yes
endif
endif
endif

ifneq ($(strip $(CUSTOM_SPLASH)),)
ifneq ($(CUSTOM_SPLASH_SUPPORTED),yes)
$(error CUSTOM_SPLASH is supported only for ipodmini2g firmware and simulator builds)
endif
endif

ifneq ($(filter-out 0 1,$(strip $(HIDE_BOOT_VERSION))),)
$(error HIDE_BOOT_VERSION must be empty, 0, or 1)
endif
HIDE_BOOT_VERSION_VALUE := $(if $(filter 1,$(strip $(HIDE_BOOT_VERSION))),1,0)
ifeq ($(HIDE_BOOT_VERSION_VALUE),1)
ifneq ($(CUSTOM_SPLASH_SUPPORTED),yes)
$(error HIDE_BOOT_VERSION is supported only for ipodmini2g firmware and simulator builds)
endif
endif

ifneq ($(strip $(BMP2RB_MONO)),)
BMP = $(call preprocess, $(BITMAPDIR)/mono/SOURCES)
endif
ifneq ($(strip $(BMP2RB_NATIVE)),)
BMP += $(call preprocess, $(BITMAPDIR)/native/SOURCES)
endif
ifneq ($(strip $(BMP2RB_REMOTEMONO)),)
BMP += $(call preprocess, $(BITMAPDIR)/remote_mono/SOURCES)
endif
ifneq ($(strip $(BMP2RB_REMOTENATIVE)),)
BMP += $(call preprocess, $(BITMAPDIR)/remote_native/SOURCES)
endif

# bmp2rb writes bitmaps/<name>.h while generating <name>.<size>.c, so the
# generated .c files stand in for the headers.
BMPCFILES = $(call full_path_subst,$(ROOTDIR)/%.bmp,$(BUILDDIR)/%.c,$(BMP))
GENERATED_HEADERS += $(BMPCFILES)
bmp_hdr = $(BMPINCDIR)/$(firstword $(subst ., ,$(notdir $(1)))).h
$(foreach c,$(BMPCFILES),$(eval $(call bmp_hdr,$(c)): $(c)))
# empty recipe: make re-reads the header's mtime after bmp2rb has written it
$(sort $(foreach c,$(BMPCFILES),$(call bmp_hdr,$(c)))): ;

# pattern rules to create .c files from .bmp, one for each subdir:
$(BUILDDIR)/apps/bitmaps/mono/%.c: $(ROOTDIR)/apps/bitmaps/mono/%.bmp $(TOOLSDIR)/bmp2rb
	$(SILENT)mkdir -p $(dir $@) $(BMPINCDIR)
	$(call PRINTS,BMP2RB $(<F))$(BMP2RB_MONO) -b -h $(BMPINCDIR) $< > $@

$(BUILDDIR)/apps/bitmaps/native/%.c: $(ROOTDIR)/apps/bitmaps/native/%.bmp $(TOOLSDIR)/bmp2rb
	$(SILENT)mkdir -p $(dir $@) $(BMPINCDIR)
	$(call PRINTS,BMP2RB $(<F))$(BMP2RB_NATIVE) -b -h $(BMPINCDIR) $< > $@

$(BUILDDIR)/apps/bitmaps/remote_mono/%.c: $(ROOTDIR)/apps/bitmaps/remote_mono/%.bmp $(TOOLSDIR)/bmp2rb
	$(SILENT)mkdir -p $(dir $@) $(BMPINCDIR)
	$(call PRINTS,BMP2RB $(<F))$(BMP2RB_REMOTEMONO) -b -h $(BMPINCDIR) $< > $@

$(BUILDDIR)/apps/bitmaps/remote_native/%.c: $(ROOTDIR)/apps/bitmaps/remote_native/%.bmp $(TOOLSDIR)/bmp2rb
	$(SILENT)mkdir -p $(dir $@) $(BMPINCDIR)
	$(call PRINTS,BMP2RB $(<F))$(BMP2RB_REMOTENATIVE) -b -h $(BMPINCDIR) $< > $@

ifeq ($(CUSTOM_SPLASH_SUPPORTED),yes)
export CUSTOM_SPLASH

CUSTOM_SPLASH_TOOL = $(ROOTDIR)/tools/custom_splash.pl
CUSTOM_SPLASH_DIR = $(BUILDDIR)/apps/bitmaps/native/custom-splash
CUSTOM_SPLASH_INPUT = $(CUSTOM_SPLASH_DIR)/selected.bmp
CUSTOM_SPLASH_STATE = $(CUSTOM_SPLASH_DIR)/selection.state
CUSTOM_SPLASH_LOGO_C = $(BUILDDIR)/apps/bitmaps/native/rockboxlogo.138x46x2.c
CUSTOM_SPLASH_STOCK = $(BITMAPDIR)/native/rockboxlogo.138x46x2.bmp
HIDE_BOOT_VERSION_STATE = $(BUILDDIR)/apps/hide-boot-version.state

.PHONY: custom-splash-refresh
.PHONY: hide-boot-version-refresh

# Refresh selection metadata each invocation. The helper only changes the
# staged BMP and state-file timestamps when the selected path or image changes.
$(CUSTOM_SPLASH_STATE): custom-splash-refresh $(CUSTOM_SPLASH_TOOL) $(CUSTOM_SPLASH_STOCK)
	$(SILENT)perl "$(CUSTOM_SPLASH_TOOL)" prepare "$(CUSTOM_SPLASH_STOCK)" "$(CUSTOM_SPLASH_INPUT)" "$@"

# CFLAGS changes alone do not invalidate main.o, so persist the selected state
# and rebuild that object only when the option changes.
$(HIDE_BOOT_VERSION_STATE): hide-boot-version-refresh
	$(SILENT)mkdir -p "$(dir $@)"
	$(SILENT)tmp="$@.tmp.$$$$"; printf '%s\n' "$(HIDE_BOOT_VERSION_VALUE)" > "$$tmp" && if cmp -s "$$tmp" "$@"; then rm -f "$$tmp"; else mv -f "$$tmp" "$@"; fi

$(BUILDDIR)/apps/main.o: $(HIDE_BOOT_VERSION_STATE)
ifeq ($(HIDE_BOOT_VERSION_VALUE),1)
$(BUILDDIR)/apps/main.o: CFLAGS += -DHIDE_BOOT_VERSION
endif

# Convert into temporary files and publish the generated header/source only
# after bmp2rb succeeds and the outputs have been checked.
$(CUSTOM_SPLASH_LOGO_C): $(CUSTOM_SPLASH_STATE) $(TOOLSDIR)/bmp2rb $(CUSTOM_SPLASH_TOOL)
	$(call PRINTS,BMP2RB rockboxlogo.138x46x2.bmp)
	$(SILENT)perl "$(CUSTOM_SPLASH_TOOL)" convert "$(TOOLSDIR)/bmp2rb" 6 "$(CUSTOM_SPLASH_INPUT)" "$(CUSTOM_SPLASH_DIR)" "$(BMPINCDIR)" "$@"
endif

ifdef APP_TYPE
ifeq (,$(findstring psp, $(MODELNAME)))
# Bitmaps must be explicitly Position independent to avoid linker warnings
$(BUILDDIR)/apps/bitmaps/native/%.o: CFLAGS += -fPIC
$(BUILDDIR)/apps/bitmaps/mono/%.o: CFLAGS += -fPIC
$(BUILDDIR)/apps/bitmaps/remote_mono/%.o: CFLAGS += -fPIC
$(BUILDDIR)/apps/bitmaps/remote_native/%.o: CFLAGS += -fPIC
endif
endif
