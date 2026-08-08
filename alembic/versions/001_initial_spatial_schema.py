"""Initial spatial schema with PostGIS support

Revision ID: 001_initial_spatial_schema
Revises: 
Create Date: 2026-08-26 22:30:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
import geoalchemy2

# revision identifiers, used by Alembic.
revision: str = '001_initial_spatial_schema'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Enable PostGIS extension
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis;")

    # 2. Create Enums
    department_enum = postgresql.ENUM(
        'roadways', 'sanitation', 'water_sewage', 'electrical_lighting',
        name='department_type_enum',
        create_type=False
    )
    department_enum.create(op.get_bind(), checkfirst=True)

    worker_status_enum = postgresql.ENUM(
        'available', 'dispatched', 'on_site', 'offline',
        name='worker_status_enum',
        create_type=False
    )
    worker_status_enum.create(op.get_bind(), checkfirst=True)

    issue_severity_enum = postgresql.ENUM(
        'low', 'medium', 'high', 'critical',
        name='issue_severity_enum',
        create_type=False
    )
    issue_severity_enum.create(op.get_bind(), checkfirst=True)

    issue_status_enum = postgresql.ENUM(
        'reported', 'triaged', 'assigned', 'in_progress', 'resolved', 'cancelled',
        name='issue_status_enum',
        create_type=False
    )
    issue_status_enum.create(op.get_bind(), checkfirst=True)

    # 3. Create Departments Table
    op.create_table(
        'departments',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('code', sa.Enum('roadways', 'sanitation', 'water_sewage', 'electrical_lighting', name='department_type_enum'), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_departments_code'), 'departments', ['code'], unique=True)
    op.create_index(op.f('ix_departments_name'), 'departments', ['name'], unique=True)

    # 4. Create Workers Table with Geometry Point
    op.create_table(
        'workers',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('phone', sa.String(length=30), nullable=True),
        sa.Column('department_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.Enum('available', 'dispatched', 'on_site', 'offline', name='worker_status_enum'), nullable=False),
        sa.Column('location', geoalchemy2.types.Geometry(geometry_type='POINT', srid=4326, from_text='ST_GeomFromEWKT', name='geometry', nullable=False), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_workers_department_id'), 'workers', ['department_id'], unique=False)
    op.create_index(op.f('ix_workers_name'), 'workers', ['name'], unique=False)
    op.create_index(op.f('ix_workers_status'), 'workers', ['status'], unique=False)
    op.create_index('idx_workers_location', 'workers', ['location'], unique=False, postgresql_using='gist')

    # 5. Create Issues Table with Geometry Point
    op.create_table(
        'issues',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('ticket_number', sa.String(length=50), nullable=False),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('raw_description', sa.Text(), nullable=False),
        sa.Column('department_id', sa.Integer(), nullable=True),
        sa.Column('severity', sa.Enum('low', 'medium', 'high', 'critical', name='issue_severity_enum'), nullable=False),
        sa.Column('status', sa.Enum('reported', 'triaged', 'assigned', 'in_progress', 'resolved', 'cancelled', name='issue_status_enum'), nullable=False),
        sa.Column('location', geoalchemy2.types.Geometry(geometry_type='POINT', srid=4326, from_text='ST_GeomFromEWKT', name='geometry', nullable=False), nullable=False),
        sa.Column('address_text', sa.String(length=255), nullable=True),
        sa.Column('citizen_contact', sa.String(length=100), nullable=True),
        sa.Column('assigned_worker_id', sa.Integer(), nullable=True),
        sa.Column('assigned_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('triage_confidence', sa.Float(), nullable=False, server_default='0.0'),
        sa.Column('triage_reasoning', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['assigned_worker_id'], ['workers.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_issues_assigned_worker_id'), 'issues', ['assigned_worker_id'], unique=False)
    op.create_index(op.f('ix_issues_department_id'), 'issues', ['department_id'], unique=False)
    op.create_index(op.f('ix_issues_severity'), 'issues', ['severity'], unique=False)
    op.create_index(op.f('ix_issues_status'), 'issues', ['status'], unique=False)
    op.create_index(op.f('ix_issues_ticket_number'), 'issues', ['ticket_number'], unique=True)
    op.create_index('idx_issues_location', 'issues', ['location'], unique=False, postgresql_using='gist')

    # 6. Create Dispatch Logs Table
    op.create_table(
        'dispatch_logs',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('issue_id', sa.Integer(), nullable=False),
        sa.Column('worker_id', sa.Integer(), nullable=False),
        sa.Column('calculated_distance_km', sa.Float(), nullable=False),
        sa.Column('priority_score', sa.Float(), nullable=False),
        sa.Column('dispatched_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(['issue_id'], ['issues.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['worker_id'], ['workers.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_dispatch_logs_dispatched_at'), 'dispatch_logs', ['dispatched_at'], unique=False)
    op.create_index(op.f('ix_dispatch_logs_issue_id'), 'dispatch_logs', ['issue_id'], unique=False)
    op.create_index(op.f('ix_dispatch_logs_worker_id'), 'dispatch_logs', ['worker_id'], unique=False)


def downgrade() -> None:
    op.drop_table('dispatch_logs')
    op.drop_index('idx_issues_location', table_name='issues', postgresql_using='gist')
    op.drop_table('issues')
    op.drop_index('idx_workers_location', table_name='workers', postgresql_using='gist')
    op.drop_table('workers')
    op.drop_table('departments')

    op.execute("DROP TYPE IF EXISTS issue_status_enum;")
    op.execute("DROP TYPE IF EXISTS issue_severity_enum;")
    op.execute("DROP TYPE IF EXISTS worker_status_enum;")
    op.execute("DROP TYPE IF EXISTS department_type_enum;")
