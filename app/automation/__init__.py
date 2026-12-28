"""Automation modules for GPS tracking vendors."""

from .transight import run_transight_automation
from .sensel import run_sensel_automation
from .ops import run_ops_automation
from .excel_export import run_excel_export_automation
from .force import run_force_automation
from .tata import run_tata_automation
from .eicher import run_eicher_automation

try:
    from .aditi import run_aditi_automation
except (ImportError, ModuleNotFoundError):
    try:
        from .aditi_api import run_aditi_automation
    except (ImportError, ModuleNotFoundError):
        async def run_aditi_automation(*args, **kwargs):
            raise NotImplementedError("Aditi automation is being migrated to API service.")

try:
    from .mapmyindia import run_mapmyindia_automation
except (ImportError, ModuleNotFoundError):
    from .Mapmyindia import run_mapmyindia_automation

__all__ = [
    "run_transight_automation",
    "run_aditi_automation",
    "run_sensel_automation",
    "run_mapmyindia_automation",
    "run_force_automation",
    "run_tata_automation",
    "run_eicher_automation",
    "run_ops_automation",
    "run_excel_export_automation",
]
