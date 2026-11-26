"""Database adapter: SQLite locally, PostgreSQL via DATABASE_URL in hosting."""
import os
from pathlib import Path
from contextlib import contextmanager

from dotenv import load_dotenv
from sqlalchemy import create_engine, text, MetaData, Table, Column, String, Integer, ForeignKey, UniqueConstraint, CheckConstraint
from sqlalchemy.engine import Engine

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')


def database_url() -> str:
    url = os.getenv('DATABASE_URL', '').strip()
    if url:
        if url.startswith('postgres://'):
            url = 'postgresql://' + url[len('postgres://'):]
        if url.startswith('postgresql://'):
            url = url.replace('postgresql://', 'postgresql+psycopg://', 1)
        return url
    path = Path(os.getenv('DATABASE_PATH', 'data/medipoint.db'))
    path = path if path.is_absolute() else ROOT / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return 'sqlite:///' + str(path)


ENGINE: Engine = create_engine(database_url(), pool_pre_ping=True)
METADATA = MetaData()
DOCTORS = Table('doctors', METADATA,
    Column('id', String(15), primary_key=True),
    Column('full_name', String(120), nullable=False),
    Column('specialty', String(90), nullable=False),
    Column('experience_years', Integer, nullable=False),
    Column('availability', String(90), nullable=False),
    CheckConstraint('experience_years >= 0', name='ck_doctor_experience'))
APPOINTMENTS = Table('appointments', METADATA,
    Column('id', Integer, primary_key=True, autoincrement=True),
    Column('patient_name', String(120), nullable=False),
    Column('doctor_id', String(15), ForeignKey('doctors.id'), nullable=False),
    Column('appointment_date', String(10), nullable=False),
    Column('appointment_time', String(5), nullable=False),
    Column('phone', String(25), nullable=False),
    Column('created_at', String(30), nullable=False, server_default=text('CURRENT_TIMESTAMP')),
    UniqueConstraint('doctor_id', 'appointment_date', 'appointment_time', name='uq_doctor_slot'))


@contextmanager
def connection():
    with ENGINE.begin() as conn:
        yield conn


SEED_DOCTORS = [
    {'id': a, 'full_name': b, 'specialty': c, 'experience_years': d, 'availability': e}
    for a, b, c, d, e in [
        ('sad', 'Алия Садыкова', 'Терапевт', 8, 'Доступен сегодня'),
        ('akh', 'Данияр Ахметов', 'Кардиолог', 12, 'Завтра'),
        ('kim', 'Мария Ким', 'Невролог', 6, 'На этой неделе'),
        ('nur', 'Нурай Омарова', 'Педиатр', 9, 'Доступен сегодня'),
        ('sar', 'Сергей Волков', 'Офтальмолог', 15, 'Завтра'),
        ('ali', 'Алишер Беков', 'ЛОР', 7, 'На этой неделе'),
        ('din', 'Динара Есенова', 'Дерматолог', 10, 'Доступен сегодня'),
        ('ars', 'Арсен Касымов', 'Хирург', 13, 'Завтра'),
    ]
]
SEED_APPOINTMENTS = [
    {'patient_name': f'Тестовый пациент {i+1}', 'doctor_id': doctor['id'],
     'appointment_date': f'2027-01-{12+i:02d}',
     'appointment_time': ['09:00','10:30','12:00','14:00','16:30'][i % 5],
     'phone': f'+770000000{i+1:02d}'}
    for i, doctor in enumerate(SEED_DOCTORS)
]


def initialize():
    METADATA.create_all(ENGINE)
    with connection() as db:
        exists = db.execute(text('SELECT COUNT(*) FROM doctors')).scalar_one()
        if not exists:
            db.execute(DOCTORS.insert(), SEED_DOCTORS)
            db.execute(APPOINTMENTS.insert(), SEED_APPOINTMENTS)
