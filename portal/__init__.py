"""Multi-tenant client intelligence portal.

Stage 1 starts with Emerald Solutions. The live OSINT map and existing
GeoRiskGlobal routes stay unchanged. Portal pages live under /portal and
under tenant aliases such as /emerald. On emerald-georisk.com the site
root opens the Emerald portal.
"""

from __future__ import annotations

from portal.routes import install

__all__ = ["install"]
