"""The background thread owns the directory lock until all children finish."""

import os
from contracts.execution import coordinate


def run_job(base, fd, job):
    try:
        coordinate(base)
    finally:
        job.update(running=False, stage_running=None)
        os.close(fd)
