import time

from mccode import creative_studio, decompilation


def test_creative_studio_memory_job_history_is_bounded_without_touching_active_jobs():
    with creative_studio.JOBS_LOCK:
        creative_studio.JOBS.clear()
        for number in range(90):
            creative_studio.JOBS['done-' + str(number)] = {
                'id': 'done-' + str(number), 'status': 'completed', 'updated': time.time() - 1000 + number,
            }
        for number in range(4):
            creative_studio.JOBS['active-' + str(number)] = {
                'id': 'active-' + str(number), 'status': 'running', 'updated': time.time() + number,
            }
        creative_studio._prune_memory_jobs_locked()
        remaining = dict(creative_studio.JOBS)
        creative_studio.JOBS.clear()

    assert len(remaining) <= creative_studio.MAX_MEMORY_JOBS
    assert all('active-' + str(number) in remaining for number in range(4))


def test_decompilation_memory_job_history_is_bounded_without_touching_active_jobs():
    with decompilation.LOCK:
        decompilation.JOBS.clear()
        for number in range(50):
            decompilation.JOBS['done-' + str(number)] = {
                'id': 'done-' + str(number), 'status': 'complete', 'finished_at': '2026-01-01T00:%02d:00+00:00' % (number % 60),
            }
        for number in range(3):
            decompilation.JOBS['active-' + str(number)] = {
                'id': 'active-' + str(number), 'status': 'analyzing', 'started_at': '2026-01-01T01:00:00+00:00',
            }
        decompilation._prune_jobs_locked()
        remaining = dict(decompilation.JOBS)
        decompilation.JOBS.clear()

    assert len(remaining) <= decompilation.MAX_MEMORY_JOBS
    assert all('active-' + str(number) in remaining for number in range(3))
