#!/usr/bin/env python3
"""Exercise the marker using a Rockbox database tool and simulator build."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import wave


def wait_for(predicate, process, description, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"simulator exited while waiting for {description}")
        if predicate():
            return
        time.sleep(0.1)
    raise RuntimeError(f"timed out waiting for {description}")


def start_simulator(binary, root):
    env = os.environ.copy()
    env.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    log = open(root / "simulator.log", "ab")
    process = subprocess.Popen(
        [str(binary), "--root", str(root), "--nobackground"],
        cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT,
    )
    process.log = log
    return process


def stop_simulator(process):
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
        process.log.close()
        raise RuntimeError("simulator did not terminate")
    process.log.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database_tool", type=Path)
    parser.add_argument("simulator", type=Path)
    args = parser.parse_args()
    database_tool = args.database_tool.resolve(strict=True)
    simulator = args.simulator.resolve(strict=True)

    with tempfile.TemporaryDirectory(prefix="rockbox-marker-") as temp:
        root = Path(temp)
        rockbox = root / ".rockbox"
        rockbox.mkdir()
        (rockbox / "database.ignore").touch()
        # Simulator disables dircache, so a RAM cache supplies commit memory.
        (rockbox / "config.cfg").write_text("tagcache_ram: on\n")
        with wave.open(str(root / "fixture.wav"), "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(8000)
            audio.writeframes(b"\0\0" * 8000)
        subprocess.run([str(database_tool)], cwd=root, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if not (rockbox / "database_idx.tcd").is_file():
            raise RuntimeError("database tool did not create an index")
        # Add media after the initial build so acknowledgment must follow a scan.
        shutil.copyfile(root / "fixture.wav", root / "new-episode.wav")

        marker = rockbox / "tagcache_update.pending"
        delayed = rockbox / "database_commit.ignore"
        temporary = rockbox / "database_tmp.tcd"
        delayed.touch()
        marker.touch()
        process = start_simulator(simulator, root)
        try:
            wait_for(temporary.is_file, process, "a delayed temporary database")
            # The ignore file prevents commit, so the request must survive.
            time.sleep(2)
            if not marker.is_file():
                raise AssertionError("delayed commit removed the marker")
        finally:
            stop_simulator(process)

        delayed.unlink()
        process = start_simulator(simulator, root)
        try:
            try:
                wait_for(lambda: not marker.exists(), process, "marker acknowledgment")
            except RuntimeError as error:
                log = (root / "simulator.log").read_text(errors="replace")
                files = ", ".join(
                    f"{path.relative_to(root)} ({path.stat().st_size} bytes)"
                    for path in root.rglob("*") if path.is_file()
                )
                raise RuntimeError(
                    f"{error}\nFiles: {files}\nSimulator log:\n{log[-10000:]}"
                ) from error
            if not (rockbox / "database_idx.tcd").is_file():
                raise AssertionError("database index missing after update")
            if b"new-episode.wav" not in (rockbox / "database_4.tcd").read_bytes():
                raise AssertionError("updated filename index does not contain new media")
        finally:
            stop_simulator(process)
        print("TagCache marker retained on delayed commit and removed after retry")


if __name__ == "__main__":
    main()
