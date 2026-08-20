"""
Test settings — inherits from dev.py and enables eager Celery task execution for pytest.
"""
from .dev import *  # noqa: F401,F403

# Celery task eager execution for unit/integration tests
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_TASK_STORE_EAGER_RESULT = True
