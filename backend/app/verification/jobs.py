import logging
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore, Event, Lock

from app.core.errors import InputError
from app.verification.service import now


class QueueFull(Exception):
    pass


class VerificationJobs:
    """One running experiment and one queued job. Operate one API process per graph."""

    def __init__(self, service):
        self.service = service
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="verification")
        self.capacity = BoundedSemaphore(2)
        self.lock = Lock()
        self.events = {}
        self.recovered = False

    def submit(self, request):
        if not self.capacity.acquire(blocking=False):
            raise QueueFull("Verification capacity reached: one running and one queued job")
        try:
            with self.lock:
                if not self.recovered:
                    self.recover()
            experiment = self.service.create(request)
            event = Event()
            with self.lock:
                self.events[experiment.id] = event
            self.executor.submit(self._execute, experiment.id, event)
            return experiment
        except Exception:
            self.capacity.release()
            raise

    def _execute(self, experiment_id, event):
        try:
            self.service.execute(experiment_id, event)
        except Exception:
            logging.getLogger(__name__).exception(
                "Verification %s could not finalize; persisted unfinished jobs require restart recovery",
                experiment_id,
            )
        finally:
            with self.lock:
                self.events.pop(experiment_id, None)
            self.capacity.release()

    def cancel(self, experiment_id):
        experiment = self.service.graph.experiment(experiment_id)
        if experiment.state == "FINISHED":
            return experiment
        with self.lock:
            event = self.events.get(experiment_id)
            if event is None:
                raise InputError(
                    "Experiment is not owned by this process; restart recovery is required"
                )
            event.set()
        return experiment

    def recover(self):
        # Called once on server startup. Never re-execute stale evidence after a crash.
        rows = self.service.graph.query("MATCH (e:Experiment) WHERE e.finalized=false RETURN e.key")
        for row in rows:
            e = self.service.graph.experiment(row[0])
            e.state, e.status = "FINISHED", "ERROR"
            e.reason = "Service restarted before finalization; retained partial evidence, no result inferred"
            e.finished_at = now()
            self.service.graph.save_experiment(e)

        self.recovered = True

    def close(self):
        with self.lock:
            for event in self.events.values():
                event.set()
        self.executor.shutdown(wait=True, cancel_futures=False)
