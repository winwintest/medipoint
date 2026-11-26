"""MediPoint Lab 4: full-stack integration, FastAPI REST API, SQLite/Postgres."""
import os
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Path as PathParam, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError

from .db import ROOT, connection, initialize, APPOINTMENTS


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize()
    yield


app = FastAPI(title='MediPoint API', version='2.0.0', lifespan=lifespan,
              description='Лабораторная работа №4: асинхронный клиент и REST API с базой данных')
origins = [s.strip().rstrip('/') for s in os.getenv('CORS_ORIGINS',
    'http://127.0.0.1:8000,http://localhost:8000,http://127.0.0.1:5500,http://localhost:5500').split(',') if s.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=['GET','POST','PUT','DELETE','OPTIONS'],
                   allow_headers=['Content-Type','Accept'], allow_credentials=False)


class Doctor(BaseModel):
    id: str
    full_name: str
    specialty: str
    experience_years: int
    availability: str


class AppointmentInput(BaseModel):
    patient_name: str = Field(min_length=2, max_length=120)
    doctor_id: str = Field(min_length=1)
    appointment_date: date
    appointment_time: str = Field(pattern=r'^([01]\d|2[0-3]):[0-5]\d$')
    phone: str = Field(min_length=10, max_length=25)

    @field_validator('patient_name')
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError('Имя должно содержать не менее 2 символов')
        return value

    @field_validator('phone')
    @classmethod
    def validate_phone(cls, value: str) -> str:
        value = value.strip()
        count = sum(ch.isdigit() for ch in value)
        if not 10 <= count <= 15:
            raise ValueError('Номер телефона должен содержать 10–15 цифр')
        return value

    @field_validator('appointment_date')
    @classmethod
    def validate_date(cls, value: date) -> date:
        if value < date.today():
            raise ValueError('Дата приёма не может быть в прошлом')
        return value


class Appointment(AppointmentInput):
    id: int
    created_at: str


def as_dict(row):
    if row is None:
        return None
    record = dict(row)
    if not isinstance(record['created_at'], str):
        record['created_at'] = str(record['created_at'])
    return record


@app.get('/api/health', tags=['Сервис'])
def health():
    with connection() as db:
        db.execute(text('SELECT 1'))
    return {'status': 'ok', 'service': 'MediPoint API'}


@app.get('/api/doctors', response_model=list[Doctor], tags=['Врачи'])
def get_doctors():
    with connection() as db:
        return [dict(r) for r in db.execute(text('SELECT * FROM doctors ORDER BY id')).mappings().all()]


@app.get('/api/doctors/{doctor_id}', response_model=Doctor, tags=['Врачи'])
def get_doctor(doctor_id: str):
    with connection() as db:
        row = db.execute(text('SELECT * FROM doctors WHERE id=:id'), {'id':doctor_id}).mappings().first()
    if row is None:
        raise HTTPException(404, 'Врач не найден')
    return dict(row)


@app.get('/api/appointments', response_model=list[Appointment], tags=['Записи'])
def get_appointments():
    with connection() as db:
        rows = db.execute(text('SELECT * FROM appointments ORDER BY appointment_date, appointment_time, id')).mappings().all()
        return [as_dict(row) for row in rows]


@app.get('/api/appointments/{appointment_id}', response_model=Appointment, tags=['Записи'])
def get_appointment(appointment_id: Annotated[int, PathParam(ge=1)]):
    with connection() as db:
        row = db.execute(text('SELECT * FROM appointments WHERE id=:id'), {'id':appointment_id}).mappings().first()
    if row is None:
        raise HTTPException(404, 'Запись не найдена')
    return as_dict(row)


def doctor_exists(db, doctor_id):
    return db.execute(text('SELECT 1 FROM doctors WHERE id=:id'), {'id':doctor_id}).first() is not None


@app.post('/api/appointments', response_model=Appointment, status_code=status.HTTP_201_CREATED, tags=['Записи'])
def create_appointment(payload: AppointmentInput):
    with connection() as db:
        if not doctor_exists(db, payload.doctor_id):
            raise HTTPException(404, 'Указанный врач не найден')
        try:
            result = db.execute(APPOINTMENTS.insert().returning(APPOINTMENTS.c.id), {
                'patient_name':payload.patient_name, 'doctor_id':payload.doctor_id,
                'appointment_date':payload.appointment_date.isoformat(),
                'appointment_time':payload.appointment_time,'phone':payload.phone})
            new_id = result.scalar_one()
            row = db.execute(text('SELECT * FROM appointments WHERE id=:id'), {'id':new_id}).mappings().one()
        except IntegrityError as exc:
            raise HTTPException(409, 'Это время у врача уже занято') from exc
    return as_dict(row)


@app.put('/api/appointments/{appointment_id}', response_model=Appointment, tags=['Записи'])
def update_appointment(appointment_id: Annotated[int, PathParam(ge=1)], payload: AppointmentInput):
    with connection() as db:
        if not doctor_exists(db, payload.doctor_id):
            raise HTTPException(404, 'Указанный врач не найден')
        if not db.execute(text('SELECT 1 FROM appointments WHERE id=:id'), {'id':appointment_id}).first():
            raise HTTPException(404, 'Запись не найдена')
        try:
            db.execute(text('''UPDATE appointments SET patient_name=:patient, doctor_id=:doctor,
                appointment_date=:date, appointment_time=:time, phone=:phone WHERE id=:id'''), {
                'patient':payload.patient_name, 'doctor':payload.doctor_id,
                'date':payload.appointment_date.isoformat(), 'time':payload.appointment_time,
                'phone':payload.phone, 'id':appointment_id})
            row = db.execute(text('SELECT * FROM appointments WHERE id=:id'), {'id':appointment_id}).mappings().one()
        except IntegrityError as exc:
            raise HTTPException(409, 'Это время у врача уже занято') from exc
    return as_dict(row)


@app.delete('/api/appointments/{appointment_id}', status_code=status.HTTP_204_NO_CONTENT, tags=['Записи'])
def delete_appointment(appointment_id: Annotated[int, PathParam(ge=1)]):
    with connection() as db:
        result = db.execute(text('DELETE FROM appointments WHERE id=:id'), {'id':appointment_id})
        if result.rowcount == 0:
            raise HTTPException(404, 'Запись не найдена')


FRONTEND_DIR = ROOT / 'frontend'
app.mount('/css', StaticFiles(directory=FRONTEND_DIR / 'css'), name='css')
app.mount('/js', StaticFiles(directory=FRONTEND_DIR / 'js'), name='js')
app.mount('/images', StaticFiles(directory=FRONTEND_DIR / 'images'), name='images')


@app.get('/', include_in_schema=False)
def homepage():
    return FileResponse(FRONTEND_DIR / 'index.html')
