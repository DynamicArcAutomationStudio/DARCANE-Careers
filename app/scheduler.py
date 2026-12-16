"""Daily automatic run.

Windows: a Task Scheduler task named "DArcane Careers" that runs once a day, and catches up
         when the computer was asleep or off at the scheduled time.
Mac/Linux: one line in your crontab, marked "# darcane-careers".

Both start a small launcher script in your data folder (run_darcane.cmd / run_darcane.sh),
which writes everything it prints to logs/scheduled.log.
"""
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

import paths

TASK_NAME = "DarcaneCareers"
CRON_TAG = "# darcane-careers"
WINDOWS = sys.platform.startswith("win")


def parse_time(text):
    m = re.fullmatch(r"\s*(\d{1,2})(?::?(\d{2}))?\s*(am|pm)?\s*", str(text or ""), re.I)
    if not m:
        raise ValueError("type a time like 07:30 or 7:30am")
    h, mnt, ampm = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").lower()
    if ampm == "pm" and h < 12:
        h += 12
    if ampm == "am" and h == 12:
        h = 0
    if not (0 <= h <= 23 and 0 <= mnt <= 59):
        raise ValueError("type a time like 07:30 or 7:30am")
    return h, mnt


# --------------------------------------------------------------------------- launcher script in the data folder
def write_launcher(profile_path):
    data = Path(profile_path).parent
    (data / "logs").mkdir(parents=True, exist_ok=True)
    cmd = paths.self_command("--profile", str(profile_path), "run", "--today")  # honours the Day column of sites.xlsx
    log = data / "logs" / "scheduled.log"
    if WINDOWS:
        path = data / "run_darcane.cmd"
        line = subprocess.list2cmdline(cmd)
        path.write_text(
            "@echo off\r\n"
            "REM Started by the DArcane Careers daily task. Safe to run by hand too.\r\n"
            f'cd /d "{data}"\r\n'
            f'echo ==== %DATE% %TIME% >> "{log}"\r\n'
            f'{line} >> "{log}" 2>&1\r\n', encoding="utf-8")
    else:
        path = data / "run_darcane.sh"
        line = " ".join(shlex.quote(c) for c in cmd)
        path.write_text(
            "#!/bin/sh\n"
            "# Started by the DArcane Careers daily schedule. Safe to run by hand too.\n"
            f"cd {shlex.quote(str(data))} || exit 1\n"
            f"echo \"==== $(date)\" >> {shlex.quote(str(log))}\n"
            f"{line} >> {shlex.quote(str(log))} 2>&1\n", encoding="utf-8")
        path.chmod(0o755)
    return path


# --------------------------------------------------------------------------- Windows: Task Scheduler
def task_xml(launcher, hour, minute):
    """A daily task for the current user that catches up after sleep and runs on battery."""
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>DArcane Careers daily run (created by DArcane Careers Setup)</Description></RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>2020-01-01T{hour:02d}:{minute:02d}:00</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>
  </Triggers>
  <Principals><Principal id="Author"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable>
    <ExecutionTimeLimit>PT6H</ExecutionTimeLimit>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(str(launcher))}</Command>
      <WorkingDirectory>{escape(str(Path(launcher).parent))}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def _schtasks(*args):
    return subprocess.run(["schtasks", *args], capture_output=True, text=True, check=False, **paths.no_window())


def _win_install(launcher, hour, minute):
    fd, xml_path = tempfile.mkstemp(suffix=".xml")
    os.close(fd)
    try:
        Path(xml_path).write_text(task_xml(launcher, hour, minute), encoding="utf-16")
        r = _schtasks("/Create", "/TN", TASK_NAME, "/XML", xml_path, "/F")
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout).strip() or "schtasks failed")
    finally:
        os.unlink(xml_path)


def _win_status():
    r = _schtasks("/Query", "/TN", TASK_NAME, "/FO", "LIST", "/V")
    if r.returncode != 0:
        return None
    nxt = re.search(r"Next Run Time:\s*(.+)", r.stdout)
    return f"on (next run: {nxt.group(1).strip()})" if nxt else "on"


def _win_remove():
    _schtasks("/Delete", "/TN", TASK_NAME, "/F")


# --------------------------------------------------------------------------- Mac and Linux: crontab
def _crontab_read():
    r = subprocess.run(["crontab", "-l"], capture_output=True, text=True, check=False)
    return r.stdout if r.returncode == 0 else ""


def _crontab_write(text):
    r = subprocess.run(["crontab", "-"], input=text, capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or "crontab failed").strip())


def cron_lines(existing, launcher=None, hour=None, minute=None):
    keep = [ln for ln in existing.splitlines() if not ln.rstrip().endswith(CRON_TAG)]
    if launcher is not None:
        keep.append(f"{minute} {hour} * * * {shlex.quote(str(launcher))} {CRON_TAG}")
    return "\n".join(keep).strip() + "\n" if keep else ""


def _cron_status():
    for ln in _crontab_read().splitlines():
        if ln.rstrip().endswith(CRON_TAG):
            parts = ln.split()
            return f"on (daily at {int(parts[1]):02d}:{int(parts[0]):02d})"
    return None


# --------------------------------------------------------------------------- public
def install(profile_path, hour, minute):
    launcher = write_launcher(profile_path)
    if WINDOWS:
        _win_install(launcher, hour, minute)
    else:
        _crontab_write(cron_lines(_crontab_read(), launcher, hour, minute))
    return launcher


def remove():
    if WINDOWS:
        _win_remove()
    else:
        _crontab_write(cron_lines(_crontab_read()))


def status():
    try:
        return _win_status() if WINDOWS else _cron_status()
    except FileNotFoundError:  # no schtasks/crontab on this system
        return None


def interactive(io, profile_path):
    io.say("\nDaily automatic run")
    current = status()
    io.say(f"  Now: {current or 'off'}")
    if sys.platform == "darwin":
        io.say("  Note: a Mac only runs it if it is awake at that time.")
    want = io.yes("  Run DArcane Careers automatically every day?", default=True)
    if not want:
        if current:
            remove()
            io.say("  Daily run switched off.")
        return
    while True:
        try:
            hour, minute = parse_time(io.ask("  At what time? (24-hour, e.g. 07:30)", "07:30"))
            break
        except ValueError as e:
            io.say(f"  {e}")
    try:
        install(profile_path, hour, minute)
        io.say(f"  Done. DArcane Careers will run every day at {hour:02d}:{minute:02d}. "
               "Close Excel before then, or that day's results go to jobs_latest.xlsx.")
    except (RuntimeError, OSError) as e:
        io.say(f"  Could not set up the daily run: {e}")
        io.say("  You can still run DArcane Careers by hand. The user guide shows how to schedule it yourself.")
