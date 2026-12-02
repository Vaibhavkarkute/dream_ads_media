"""Process-local demo runtime used by the current service adapters.

The domain services currently keep state in memory. This module makes the
shared instance explicit so API routers do not accidentally create isolated
marketplace kernels.
"""
from app.main import MarketplacePlatformKernel
from app.workers.automation_tasks import ProductionAutomationWorker

kernel = MarketplacePlatformKernel()
automation_worker = ProductionAutomationWorker(kernel)
