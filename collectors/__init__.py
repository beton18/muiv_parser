# -*- coding: utf-8 -*-
"""
Модуль коллекторов данных.
Каждый коллектор отвечает за сбор данных из определённого источника.
"""

from .maps import MapsCollector
from .review_sites import ReviewSitesCollector

__all__ = [
    "MapsCollector",
    "ReviewSitesCollector",
]

