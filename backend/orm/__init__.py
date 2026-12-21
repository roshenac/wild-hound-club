"""SQLAlchemy ORM models (PostgreSQL). Importing this package registers every table on Base.metadata."""
from orm.base import Base
from orm.members import DeletionLog, Dog, File, User, UserFavouriteSkill, WaitlistAttempt, WaitlistEntry
from orm.training import (Achievement, AppConfig, Milestone, PointsEntry, RewardClaim, Skill, SkillPass, SkillUnlock,
                          StageProgress, TrainingLog)
from orm.community import (Adventure, AdventureFavourite, AdventureReview, GeoCache, Notification, Pack, PackMember,
                           PackMessage, PackMessagePhoto, PackProfile, PackWalk, PackWalkResponse, Pod, PodCheckin,
                           PodMember, PodMessage, Report, WeatherCache)
from orm.commerce import Event, EventBooking, PaymentTransaction, ShopOrder, ShopOrderLine, ShopProduct, ShopProductSize
from orm.ops import AdminFile, ContactMessage, EmergencyPlan, MedicalCard, PackingChecklist, SiteContent

__all__ = [
    "Base", "User", "UserFavouriteSkill", "Dog", "File", "WaitlistEntry", "WaitlistAttempt", "DeletionLog",
    "Skill", "Milestone", "AppConfig", "SkillUnlock", "StageProgress", "SkillPass", "TrainingLog", "PointsEntry",
    "Achievement", "RewardClaim", "Pod", "PodMember", "PodCheckin", "PodMessage", "Report", "Notification",
    "Adventure", "AdventureFavourite", "AdventureReview", "PackProfile", "Pack", "PackMember", "PackMessage",
    "PackMessagePhoto", "PackWalk", "PackWalkResponse", "GeoCache", "WeatherCache", "Event", "EventBooking",
    "PaymentTransaction", "ShopProduct", "ShopProductSize", "ShopOrder", "ShopOrderLine", "SiteContent", "AdminFile",
    "ContactMessage", "EmergencyPlan", "MedicalCard", "PackingChecklist",
]
