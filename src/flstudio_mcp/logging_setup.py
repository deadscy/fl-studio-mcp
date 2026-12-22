import logging
import os
import sys
from logging.handlers import RotatingFileHandler


def configure_logging(log_dir):
    log_dir.mkdir(parents=True, exist_ok=True)
    handlers = [logging.StreamHandler(sys.stderr), RotatingFileHandler(
        log_dir / ("server-%s.log" % os.getpid()), maxBytes=1_000_000, backupCount=3,
        encoding="utf-8")]
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)s %(name)s %(message)s", force=True)
