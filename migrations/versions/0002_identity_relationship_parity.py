
"""Align identity schema with the original profile/subscription relationship."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002_identity_parity"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

SCHEMA = "identity"


def _inspector():
    return sa.inspect(op.get_bind())


def _table_exists(table_name: str) -> bool:
    return _inspector().has_table(table_name, schema=SCHEMA)


def _columns(table_name: str) -> set[str]:
    return {
        column["name"]
        for column in _inspector().get_columns(table_name, schema=SCHEMA)
    }


def _constraints(table_name: str) -> list[dict]:
    return _inspector().get_unique_constraints(
        table_name, schema=SCHEMA
    )


def upgrade():
    if not _table_exists("user_profiles"):
        raise RuntimeError("identity.user_profiles does not exist")

    if not _table_exists("subscriptions"):
        raise RuntimeError("identity.subscriptions does not exist")

    bind = op.get_bind()

    # Profile parity.
    if "avatar_url" not in _columns("user_profiles"):
        op.add_column(
            "user_profiles",
            sa.Column("avatar_url", sa.Text(), nullable=True),
            schema=SCHEMA,
        )

    # Subscription timestamp parity.
    subscription_columns = _columns("subscriptions")

    if "cancelled_at" not in subscription_columns:
        op.add_column(
            "subscriptions",
            sa.Column(
                "cancelled_at",
                sa.DateTime(timezone=True),
                nullable=True,
            ),
            schema=SCHEMA,
        )

    if "updated_at" not in subscription_columns:
        op.add_column(
            "subscriptions",
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=True,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            schema=SCHEMA,
        )

        op.execute(
            sa.text(
                """
                UPDATE identity.subscriptions
                SET updated_at = CURRENT_TIMESTAMP
                WHERE updated_at IS NULL
                """
            )
        )

        op.alter_column(
            "subscriptions",
            "updated_at",
            schema=SCHEMA,
            existing_type=sa.DateTime(timezone=True),
            nullable=False,
            server_default=None,
        )

    # UUID conversion.
    id_type = next(
        column["type"]
        for column in _inspector().get_columns(
            "subscriptions", schema=SCHEMA
        )
        if column["name"] == "id"
    )


    if isinstance(id_type, sa.Integer):
        count = bind.execute(
            sa.text("SELECT COUNT(*) FROM identity.subscriptions")
        ).scalar_one()

        if count:
            raise RuntimeError(
                "Cannot convert subscriptions.id: "
                "the table contains records. "
                "A data-preserving UUID migration is required."
            )

        sequence_name = bind.execute(
            sa.text(
                """
                SELECT pg_get_serial_sequence(
                    'identity.subscriptions', 'id'
                )
                """
            )
        ).scalar_one_or_none()

        # Remove the integer sequence default first.
        op.alter_column(
            "subscriptions",
            "id",
            schema=SCHEMA,
            existing_type=sa.Integer(),
            server_default=None,
        )

        # Detach the serial sequence from the column before dropping it.
        if sequence_name:
            preparer = bind.dialect.identifier_preparer
            quoted_sequence = ".".join(
                preparer.quote(part)
                for part in sequence_name.split(".")
            )

            op.execute(
                f"ALTER SEQUENCE {quoted_sequence} OWNED BY NONE"
            )

        # Convert the empty integer column to UUID.
        op.alter_column(
            "subscriptions",
            "id",
            schema=SCHEMA,
            existing_type=sa.Integer(),
            type_=postgresql.UUID(as_uuid=True),
            existing_nullable=False,
            postgresql_using="gen_random_uuid()",
        )

        # Remove the now-unneeded integer sequence.
        if sequence_name:
            op.execute(f"DROP SEQUENCE {quoted_sequence}")

        # Restore UUID generation at database level.
        op.alter_column(
            "subscriptions",
            "id",
            schema=SCHEMA,
            existing_type=postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
        )

    elif not isinstance(id_type, postgresql.UUID):
        raise RuntimeError(
            f"Unexpected subscriptions.id type: {id_type}"
        )


    # Replace the old non-unique user_id index.
    indexes = _inspector().get_indexes(
        "subscriptions", schema=SCHEMA
    )

    for index in indexes:
        if (
            index["name"] == "ix_identity_subscriptions_user_id"
            and index.get("column_names") == ["user_id"]
            and not index.get("unique")
        ):
            op.drop_index(
                index["name"],
                table_name="subscriptions",
                schema=SCHEMA,
            )

    # One subscription per profile.
    unique_constraints = _constraints("subscriptions")

    has_user_unique = any(
        constraint.get("column_names") == ["user_id"]
        for constraint in unique_constraints
    )

    if not has_user_unique:
        op.create_unique_constraint(
            "uq_subscriptions_user_id",
            "subscriptions",
            ["user_id"],
            schema=SCHEMA,
        )

    # Subscription -> profile relationship.
    foreign_keys = _inspector().get_foreign_keys(
        "subscriptions", schema=SCHEMA
    )

    has_profile_fk = any(
        fk.get("constrained_columns") == ["user_id"]
        and fk.get("referred_schema") == SCHEMA
        and fk.get("referred_table") == "user_profiles"
        and fk.get("referred_columns") == ["user_id"]
        for fk in foreign_keys
    )

    if not has_profile_fk:
        op.create_foreign_key(
            "fk_subscriptions_user_id_user_profiles",
            "subscriptions",
            "user_profiles",
            ["user_id"],
            ["user_id"],
            source_schema=SCHEMA,
            referent_schema=SCHEMA,
        )


def downgrade():
    raise RuntimeError(
        "This migration changes subscription IDs from integer to UUID. "
        "Automatic downgrade is intentionally disabled to prevent "
        "identifier loss. Restore from a database backup if rollback "
        "is required."
    )
