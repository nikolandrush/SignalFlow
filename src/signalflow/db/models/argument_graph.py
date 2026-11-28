"""Argument & evidence mapping (spec pipeline step 9, section 7.2 item 4)."""

from __future__ import annotations

import uuid

from sqlalchemy import Enum, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from signalflow.db.base import Base, TimestampMixin
from signalflow.db.models.enums import ArgumentEdgeType, ArgumentNodeType


class ArgumentNode(TimestampMixin, Base):
    __tablename__ = "argument_nodes"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    cluster_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("event_clusters.id", ondelete="CASCADE"), nullable=False
    )
    node_type: Mapped[ArgumentNodeType] = mapped_column(
        Enum(ArgumentNodeType, name="argument_node_type"), nullable=False
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)


class ArgumentEdge(TimestampMixin, Base):
    __tablename__ = "argument_edges"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    from_node_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("argument_nodes.id", ondelete="CASCADE"), nullable=False
    )
    to_node_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("argument_nodes.id", ondelete="CASCADE"), nullable=False
    )
    edge_type: Mapped[ArgumentEdgeType] = mapped_column(
        Enum(ArgumentEdgeType, name="argument_edge_type"), nullable=False
    )


class Evidence(TimestampMixin, Base):
    """Links an argument node back to the grounding article (spec requires
    the large LLM to be able to retrieve grounding publications, not just
    a free-text claim)."""

    __tablename__ = "evidence"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    argument_node_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("argument_nodes.id", ondelete="CASCADE"), nullable=False
    )
    article_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )
    excerpt: Mapped[str | None] = mapped_column(Text)
