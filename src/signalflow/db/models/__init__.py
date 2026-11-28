"""Import every ORM model module so Base.metadata is complete for Alembic
autogenerate and for application startup."""

from signalflow.db.models.analysis import (
    AnalysisRun,
    AnalyticalReport,
    Forecast,
    LLMCall,
    Scenario,
)
from signalflow.db.models.argument_graph import ArgumentEdge, ArgumentNode, Evidence
from signalflow.db.models.articles import (
    Article,
    ArticleDomain,
    ArticleEntity,
    ArticleTopic,
    CanonicalSource,
)
from signalflow.db.models.clustering import (
    ArticleClusterMembership,
    ClusterHistory,
    ClusterRelation,
    EventCluster,
)
from signalflow.db.models.relevance import RelevanceDecision
from signalflow.db.models.sources import Source, SourceDomain, SourceObservation, SourceProfile
from signalflow.db.models.taxonomy import Domain, Entity, Topic

__all__ = [
    "AnalysisRun",
    "AnalyticalReport",
    "Forecast",
    "LLMCall",
    "Scenario",
    "ArgumentEdge",
    "ArgumentNode",
    "Evidence",
    "Article",
    "ArticleDomain",
    "ArticleEntity",
    "ArticleTopic",
    "CanonicalSource",
    "ArticleClusterMembership",
    "ClusterHistory",
    "ClusterRelation",
    "EventCluster",
    "RelevanceDecision",
    "Source",
    "SourceDomain",
    "SourceObservation",
    "SourceProfile",
    "Domain",
    "Entity",
    "Topic",
]
