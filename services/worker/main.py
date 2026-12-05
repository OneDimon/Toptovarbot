import logging
import os
import signal
import time

from services.worker.outbox import OutboxWorker

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("toptovar.worker")


def main() -> None:
    poll_interval = float(os.getenv("WORKER_POLL_INTERVAL", "2.0"))
    worker = OutboxWorker()
    running = True

    def _stop(_signum: int, _frame: object) -> None:
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    logger.info("Outbox worker started (core=%s)", worker.core_base_url)
    while running:
        try:
            processed = worker.run_once()
            if processed > 0:
                logger.info("Processed %d outbox events", processed)
        except Exception:
            logger.exception("Outbox worker iteration failed")
        time.sleep(poll_interval)
    logger.info("Outbox worker stopped")


if __name__ == "__main__":
    main()
