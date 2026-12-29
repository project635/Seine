"""Real subprocess runner.

NOTE: exercised on real Kali hardware. In the cloud dev sandbox there is no
radio and the wireless binaries are absent, so this path is validated by
inspection + the sim/mock paths; the sibling SimRunner is what CI drives.
"""
from __future__ import annotations

import shutil
import signal
import subprocess
import threading
import time
from typing import Callable

from .base import Runner, ProcResult


class RealRunner(Runner):
    def which(self, binary: str) -> str | None:
        return shutil.which(binary)

    def run(self, cmd: list[str], timeout: int | None = None) -> ProcResult:
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return ProcResult(cmd, proc.returncode, proc.stdout, proc.stderr)
        except subprocess.TimeoutExpired as exc:
            return ProcResult(
                cmd,
                returncode=-1,
                stdout=exc.stdout or "",
                stderr=exc.stderr or "",
                timed_out=True,
            )
        except FileNotFoundError:
            return ProcResult(cmd, returncode=127, stderr=f"not found: {cmd[0]}")

    def spawn(
        self,
        cmd: list[str],
        duration: int,
        on_line: Callable[[str], None] | None = None,
    ) -> ProcResult:
        """Start a long-running tool, stream its stdout, stop after `duration`.

        Sends SIGINT first (so tools like airodump/hcxdumptool flush their
        capture files cleanly), escalating to SIGTERM/SIGKILL if needed.
        """
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
        except FileNotFoundError:
            return ProcResult(cmd, returncode=127, stderr=f"not found: {cmd[0]}")

        lines: list[str] = []

        def _pump() -> None:
            assert proc.stdout is not None
            for line in proc.stdout:
                lines.append(line.rstrip("\n"))
                if on_line:
                    on_line(line.rstrip("\n"))

        pump = threading.Thread(target=_pump, daemon=True)
        pump.start()

        deadline = time.time() + duration
        while time.time() < deadline and proc.poll() is None:
            time.sleep(0.25)

        timed_out = proc.poll() is None
        if timed_out:
            self._stop(proc)

        pump.join(timeout=2)
        return ProcResult(
            cmd,
            returncode=proc.returncode or 0,
            stdout="\n".join(lines),
            timed_out=timed_out,
        )

    @staticmethod
    def _stop(proc: subprocess.Popen) -> None:
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGKILL):
            if proc.poll() is not None:
                return
            try:
                proc.send_signal(sig)
            except ProcessLookupError:
                return
            try:
                proc.wait(timeout=3)
                return
            except subprocess.TimeoutExpired:
                continue
