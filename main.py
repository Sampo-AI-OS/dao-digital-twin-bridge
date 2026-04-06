import hashlib
import json
import random
import statistics
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

import numpy as np
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel, ConfigDict, Field
from pydantic_settings import BaseSettings
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, relationship, sessionmaker


class Settings(BaseSettings):
    database_url: str = "sqlite:///./digital_twin.db"
    secret_key: str = "dev-only-change-me"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440

    model_config = {"extra": "ignore", "env_file": ".env"}


settings = Settings()

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False} if "sqlite" in settings.database_url else {},
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


class TwinStatus(str, Enum):
    active = "active"
    inactive = "inactive"
    maintenance = "maintenance"
    error = "error"


class SubmodelType(str, Enum):
    technical_data = "TechnicalData"
    nameplate = "Nameplate"
    sensor_data = "SensorData"
    documentation = "Documentation"
    management = "ManagementData"
    simulation = "SimulationModel"
    connectivity = "Connectivity"


class SemanticStandard(str, Enum):
    iec_cdd = "IEC_CDD"
    opc_ua = "OPC_UA"
    etsi_ngsi_ld = "ETSI_NGSI-LD"
    bacnet = "BACnet"
    iso_15926 = "ISO_15926"
    aas = "AAS_IDTA"
    custom = "custom"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, nullable=False)
    email = Column(String(200), nullable=False)
    hashed_password = Column(String(300), nullable=False)
    role = Column(String(50), default="engineer")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class DigitalTwin(Base):
    __tablename__ = "digital_twins"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    global_asset_id = Column(String(300), unique=True, nullable=False)
    asset_type = Column(String(100), nullable=False)
    asset_kind = Column(String(50), default="Instance")
    description = Column(Text, nullable=True)
    manufacturer = Column(String(200), nullable=True)
    model = Column(String(200), nullable=True)
    serial_number = Column(String(200), nullable=True)
    location = Column(String(300), nullable=True)
    status = Column(String(50), default=TwinStatus.active)
    state_json = Column(Text, default="{}")
    metadata_json = Column(Text, default="{}")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    submodels = relationship("TwinSubmodel", back_populates="twin", cascade="all, delete-orphan")
    telemetry = relationship("TelemetryRecord", back_populates="twin", cascade="all, delete-orphan")
    state_history = relationship("TwinStateSnapshot", back_populates="twin", cascade="all, delete-orphan")
    anomalies = relationship("AnomalyEvent", back_populates="twin", cascade="all, delete-orphan")
    sync_events = relationship("SyncEvent", back_populates="twin", cascade="all, delete-orphan")


class TwinSubmodel(Base):
    __tablename__ = "twin_submodels"

    id = Column(Integer, primary_key=True, index=True)
    twin_id = Column(Integer, ForeignKey("digital_twins.id"), nullable=False)
    submodel_id = Column(String(200), nullable=False)
    submodel_type = Column(String(100), nullable=False)
    semantic_id = Column(String(300), nullable=True)
    elements_json = Column(Text, default="[]")
    version = Column(String(20), default="1.0")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    twin = relationship("DigitalTwin", back_populates="submodels")


class TelemetryRecord(Base):
    __tablename__ = "telemetry_records"

    id = Column(Integer, primary_key=True, index=True)
    twin_id = Column(Integer, ForeignKey("digital_twins.id"), nullable=False)
    source_platform = Column(String(100), default="direct")
    source_schema = Column(String(100), nullable=True)
    property_name = Column(String(200), nullable=False)
    semantic_concept = Column(String(300), nullable=True)
    value_raw = Column(Text, nullable=False)
    value_numeric = Column(Float, nullable=True)
    unit = Column(String(50), nullable=True)
    quality = Column(Float, default=1.0)
    recorded_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    twin = relationship("DigitalTwin", back_populates="telemetry")


class TwinStateSnapshot(Base):
    __tablename__ = "twin_state_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    twin_id = Column(Integer, ForeignKey("digital_twins.id"), nullable=False)
    state_json = Column(Text, nullable=False)
    state_hash = Column(String(64), nullable=False)
    change_source = Column(String(200), nullable=True)
    delta_json = Column(Text, default="{}")
    snapshot_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    twin = relationship("DigitalTwin", back_populates="state_history")


class SemanticMapping(Base):
    __tablename__ = "semantic_mappings"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    source_standard = Column(String(100), nullable=False)
    target_standard = Column(String(100), nullable=False)
    mappings_json = Column(Text, default="[]")
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class AnomalyEvent(Base):
    __tablename__ = "anomaly_events"

    id = Column(Integer, primary_key=True, index=True)
    twin_id = Column(Integer, ForeignKey("digital_twins.id"), nullable=False)
    property_name = Column(String(200), nullable=False)
    anomaly_type = Column(String(100), nullable=False)
    severity = Column(String(50), nullable=False)
    current_value = Column(Float, nullable=False)
    expected_range_min = Column(Float, nullable=True)
    expected_range_max = Column(Float, nullable=True)
    z_score = Column(Float, nullable=True)
    description = Column(Text, nullable=False)
    is_resolved = Column(Boolean, default=False)
    detected_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    twin = relationship("DigitalTwin", back_populates="anomalies")


class SyncEvent(Base):
    __tablename__ = "sync_events"

    id = Column(Integer, primary_key=True, index=True)
    twin_id = Column(Integer, ForeignKey("digital_twins.id"), nullable=False)
    target_platform = Column(String(100), nullable=False)
    sync_type = Column(String(50), default="full")
    status = Column(String(50), default="pending")
    properties_synced = Column(Integer, default=0)
    errors_count = Column(Integer, default=0)
    payload_hash = Column(String(64), nullable=True)
    error_details = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    completed_at = Column(DateTime(timezone=True), nullable=True)
    twin = relationship("DigitalTwin", back_populates="sync_events")


pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    to_encode["exp"] = expire
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    credentials_exception = HTTPException(status_code=401, detail="Invalid credentials", headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        username = payload.get("sub")
        if not username:
            raise credentials_exception
    except JWTError as error:
        raise credentials_exception from error
    user = db.query(User).filter(User.username == username).first()
    if not user or not user.is_active:
        raise credentials_exception
    return user


AAS_SEMANTIC_CONCEPTS = {
    "temperature": {"semantic_id": "0173-1#02-AAV232#002", "standard": "IEC_CDD", "unit": "°C"},
    "pressure": {"semantic_id": "0173-1#02-AAV326#002", "standard": "IEC_CDD", "unit": "Pa"},
    "humidity": {"semantic_id": "0173-1#02-AAV232#003", "standard": "IEC_CDD", "unit": "%"},
    "voltage": {"semantic_id": "0173-1#02-AAV327#002", "standard": "IEC_CDD", "unit": "V"},
    "current": {"semantic_id": "0173-1#02-AAV328#002", "standard": "IEC_CDD", "unit": "A"},
    "power": {"semantic_id": "0173-1#02-AAV329#002", "standard": "IEC_CDD", "unit": "W"},
    "vibration": {"semantic_id": "0173-1#02-AAV330#002", "standard": "IEC_CDD", "unit": "m/s²"},
    "flow_rate": {"semantic_id": "0173-1#02-AAV331#002", "standard": "IEC_CDD", "unit": "m³/h"},
    "position_x": {"semantic_id": "0173-1#02-AAV332#002", "standard": "IEC_CDD", "unit": "m"},
    "position_y": {"semantic_id": "0173-1#02-AAV333#002", "standard": "IEC_CDD", "unit": "m"},
    "speed": {"semantic_id": "0173-1#02-AAV334#002", "standard": "IEC_CDD", "unit": "m/s"},
    "co2_concentration": {"semantic_id": "0173-1#02-AAV335#002", "standard": "IEC_CDD", "unit": "ppm"},
    "status_code": {"semantic_id": "0173-1#02-AAV336#002", "standard": "IEC_CDD", "unit": "enum"},
}


def apply_semantic_mapping(source_data: Dict[str, Any], mapping: SemanticMapping) -> Dict[str, Any]:
    try:
        rules = json.loads(mapping.mappings_json)
    except Exception:
        return source_data
    result: Dict[str, Any] = {}
    for rule in rules:
        source_key = rule.get("source_property")
        target_key = rule.get("target_property")
        transform = rule.get("transform", "direct")
        scale = rule.get("scale", 1.0)
        offset = rule.get("offset", 0.0)
        if source_key in source_data:
            value = source_data[source_key]
            if transform == "scale_offset" and isinstance(value, (int, float)):
                value = float(value) * scale + offset
            elif transform == "kelvin_to_celsius" and isinstance(value, (int, float)):
                value = float(value) - 273.15
            elif transform == "fahrenheit_to_celsius" and isinstance(value, (int, float)):
                value = (float(value) - 32) * 5 / 9
            elif transform == "mbar_to_pa" and isinstance(value, (int, float)):
                value = float(value) * 100.0
            result[target_key] = value
    return result


def detect_anomalies_zscore(
    twin_id: int,
    property_name: str,
    current_value: float,
    db: Session,
    window_hours: int = 24,
) -> Optional[dict]:
    since = datetime.now(timezone.utc) - timedelta(hours=window_hours)
    history = db.query(TelemetryRecord).filter(
        TelemetryRecord.twin_id == twin_id,
        TelemetryRecord.property_name == property_name,
        TelemetryRecord.value_numeric.isnot(None),
        TelemetryRecord.recorded_at >= since,
    ).all()
    if len(history) < 10:
        return None
    values = [record.value_numeric for record in history]
    mean = statistics.mean(values)
    stdev = statistics.stdev(values) if len(values) > 1 else 0.0
    if stdev == 0:
        return None
    z_score = abs((current_value - mean) / stdev)
    q1 = float(np.percentile(values, 25))
    q3 = float(np.percentile(values, 75))
    iqr = q3 - q1
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr
    if z_score > 3.0:
        severity = "critical"
        anomaly_type = "statistical_outlier_critical"
    elif z_score > 2.5:
        severity = "high"
        anomaly_type = "statistical_outlier_high"
    elif z_score > 2.0 or current_value < lower or current_value > upper:
        severity = "medium"
        anomaly_type = "statistical_deviation"
    else:
        return None
    return {
        "property_name": property_name,
        "anomaly_type": anomaly_type,
        "severity": severity,
        "current_value": current_value,
        "expected_range_min": round(lower, 4),
        "expected_range_max": round(upper, 4),
        "z_score": round(z_score, 4),
        "description": (
            f"Anomaly in '{property_name}': value={current_value:.4f}, z-score={z_score:.2f}, "
            f"expected range [{lower:.4f}, {upper:.4f}], mean={mean:.4f}, std={stdev:.4f}"
        ),
    }


def compute_state_hash(state: dict) -> str:
    blob = json.dumps(state, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()


def compute_state_delta(previous: dict, current: dict) -> dict:
    delta = {}
    for key in set(list(previous.keys()) + list(current.keys())):
        if key not in previous:
            delta[key] = {"added": current[key]}
        elif key not in current:
            delta[key] = {"removed": previous[key]}
        elif previous[key] != current[key]:
            delta[key] = {"from": previous[key], "to": current[key]}
    return delta


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserCreate(BaseModel):
    username: str
    email: str
    password: str
    role: str = "engineer"


class UserOut(BaseModel):
    id: int
    username: str
    email: str
    role: str
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class DigitalTwinCreate(BaseModel):
    name: str
    asset_type: str
    asset_kind: str = "Instance"
    description: Optional[str] = None
    manufacturer: Optional[str] = None
    model: Optional[str] = None
    serial_number: Optional[str] = None
    location: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class TwinSubmodelCreate(BaseModel):
    submodel_type: str
    semantic_id: Optional[str] = None
    elements: List[Dict[str, Any]] = Field(default_factory=list)
    version: str = "1.0"


class TwinStateUpdate(BaseModel):
    state: Dict[str, Any]
    change_source: Optional[str] = "api"


class TelemetryIngest(BaseModel):
    twin_id: int
    source_platform: str = "direct"
    source_schema: Optional[str] = None
    readings: List[Dict[str, Any]]
    mapping_id: Optional[int] = None


class SemanticMappingCreate(BaseModel):
    name: str
    source_standard: str
    target_standard: str
    mappings: List[Dict[str, Any]]
    description: Optional[str] = None


class SemanticTranslateRequest(BaseModel):
    source_data: Dict[str, Any]
    mapping_id: int


class SyncTriggerRequest(BaseModel):
    target_platform: str
    sync_type: str = "full"
    properties: Optional[List[str]] = None


def seed_database(db: Session) -> None:
    if db.query(User).count() > 0:
        return
    db.add(User(username="admin", email="admin@digitaltwin.local", hashed_password=hash_password("changeme"), role="admin"))
    db.add(User(username="engineer", email="engineer@digitaltwin.local", hashed_password=hash_password("eng2024"), role="engineer"))

    rng = random.Random(42)
    twins_data = [
        {"name": "Industrial Robot ARM-7X", "asset_type": "IndustrialRobot", "manufacturer": "KUKA", "model": "KR 10 R1100", "serial_number": "KR-2024-001", "location": "Factory Floor A, Bay 3", "description": "6-axis industrial welding robot with AAS integration"},
        {"name": "Wind Turbine WT-NE-004", "asset_type": "WindTurbine", "manufacturer": "Vestas", "model": "V150-4.5 MW", "serial_number": "VST-2023-NE004", "location": "Offshore North Sea Platform 4", "description": "4.5 MW offshore wind turbine with IoT telemetry monitoring"},
        {"name": "HVAC Unit HVAC-B2-03", "asset_type": "HVACSystem", "manufacturer": "Carrier", "model": "ComfortLink II", "serial_number": "CAR-2024-B203", "location": "Building 2, Rooftop Level 3", "description": "Commercial HVAC with real-time energy and efficiency monitoring"},
        {"name": "Conveyor Belt CB-LINE-12", "asset_type": "ConveyorSystem", "manufacturer": "Siemens", "model": "Simatic ET 200SP", "serial_number": "SIE-2024-CB012", "location": "Warehouse Zone C, Line 12", "description": "High-speed package sorting conveyor with predictive maintenance"},
    ]

    twin_objects = []
    for twin_data in twins_data:
        global_id = f"urn:sampo:aas:{twin_data['asset_type'].lower()}:{twin_data['serial_number']}"
        initial_state = {
            "temperature": round(rng.uniform(18.0, 75.0), 2),
            "status_code": rng.choice([0, 1, 1, 1, 2]),
            "power": round(rng.uniform(100.0, 5000.0), 2),
            "uptime_hours": round(rng.uniform(100.0, 8760.0), 1),
        }
        twin = DigitalTwin(
            name=twin_data["name"],
            global_asset_id=global_id,
            asset_type=twin_data["asset_type"],
            manufacturer=twin_data.get("manufacturer"),
            model=twin_data.get("model"),
            serial_number=twin_data.get("serial_number"),
            location=twin_data.get("location"),
            description=twin_data.get("description"),
            state_json=json.dumps(initial_state),
            metadata_json=json.dumps({"aas_version": "3.0", "created_by": "Sampo AI OS"}),
        )
        db.add(twin)
        twin_objects.append(twin)

    db.flush()
    for twin in twin_objects:
        db.add(
            TwinSubmodel(
                twin_id=twin.id,
                submodel_id=f"urn:sampo:sm:nameplate:{twin.id}",
                submodel_type=SubmodelType.nameplate,
                semantic_id="https://admin-shell.io/zvei/nameplate/1/0/Nameplate",
                elements_json=json.dumps([
                    {"idShort": "ManufacturerName", "valueType": "string", "value": twin.manufacturer or "Unknown"},
                    {"idShort": "ManufacturerProductDesignation", "valueType": "string", "value": twin.name},
                    {"idShort": "SerialNumber", "valueType": "string", "value": twin.serial_number or "N/A"},
                ]),
            )
        )
        db.add(
            TwinSubmodel(
                twin_id=twin.id,
                submodel_id=f"urn:sampo:sm:sensordata:{twin.id}",
                submodel_type=SubmodelType.sensor_data,
                semantic_id="https://admin-shell.io/ZVEI/SensorData/1/0/SensorData",
                elements_json=json.dumps([
                    {"idShort": "temperature", "semantic_id": AAS_SEMANTIC_CONCEPTS["temperature"]["semantic_id"], "valueType": "float", "unit": "°C", "value": None},
                    {"idShort": "power", "semantic_id": AAS_SEMANTIC_CONCEPTS["power"]["semantic_id"], "valueType": "float", "unit": "W", "value": None},
                    {"idShort": "vibration", "semantic_id": AAS_SEMANTIC_CONCEPTS["vibration"]["semantic_id"], "valueType": "float", "unit": "m/s²", "value": None},
                ]),
            )
        )

    db.add(
        SemanticMapping(
            name="OPC-UA to AAS Standard Mapping",
            source_standard=SemanticStandard.opc_ua,
            target_standard=SemanticStandard.aas,
            description="Maps OPC-UA NodeId properties to AAS IDTA semantic concepts",
            mappings_json=json.dumps([
                {"source_property": "ns=2;s=Temperature", "target_property": "temperature", "transform": "direct"},
                {"source_property": "ns=2;s=Pressure", "target_property": "pressure", "transform": "mbar_to_pa", "scale": 100.0},
                {"source_property": "ns=2;s=Speed", "target_property": "speed", "transform": "direct"},
                {"source_property": "ns=2;s=Vibration", "target_property": "vibration", "transform": "direct"},
                {"source_property": "ns=2;s=PowerConsumption", "target_property": "power", "transform": "direct"},
            ]),
        )
    )

    now = datetime.now(timezone.utc)
    twin_one_id = twin_objects[0].id
    for index in range(30):
        timestamp = now - timedelta(hours=30 - index)
        for prop, base, std, unit in [("temperature", 55.0, 8.0, "°C"), ("vibration", 2.5, 0.8, "m/s²"), ("power", 3200.0, 400.0, "W")]:
            value = max(0.0, base + rng.gauss(0, std))
            db.add(
                TelemetryRecord(
                    twin_id=twin_one_id,
                    source_platform="opcua_gateway",
                    property_name=prop,
                    value_raw=str(round(value, 3)),
                    value_numeric=round(value, 3),
                    unit=unit,
                    recorded_at=timestamp,
                )
            )

    db.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="DAO Digital Twin Bridge",
    description="Semantic digital twin interoperability, telemetry ingestion, anomaly detection, and state versioning.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.get("/")
def root() -> dict:
    return {"service": "dao-digital-twin-bridge", "role": "Digital Twin IoT Bridge node", "docs": "/docs"}


@app.post("/api/v1/auth/token", response_model=TokenOut, tags=["auth"])
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == form.username).first()
    if not user or not verify_password(form.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return TokenOut(access_token=create_access_token({"sub": user.username, "role": user.role}))


@app.post("/api/v1/auth/register", response_model=UserOut, tags=["auth"])
def register(payload: UserCreate, db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == payload.username).first():
        raise HTTPException(status_code=400, detail="Username already taken")
    user = User(username=payload.username, email=payload.email, hashed_password=hash_password(payload.password), role=payload.role)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@app.post("/api/v1/twins", tags=["twins"])
def create_twin(payload: DigitalTwinCreate, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    timestamp = datetime.now(timezone.utc)
    serial = payload.serial_number or str(int(timestamp.timestamp()))
    global_id = f"urn:sampo:aas:{payload.asset_type.lower()}:{serial}"
    if db.query(DigitalTwin).filter(DigitalTwin.global_asset_id == global_id).first():
        global_id = f"{global_id}:{int(timestamp.timestamp())}"
    twin = DigitalTwin(
        name=payload.name,
        global_asset_id=global_id,
        asset_type=payload.asset_type,
        asset_kind=payload.asset_kind,
        description=payload.description,
        manufacturer=payload.manufacturer,
        model=payload.model,
        serial_number=payload.serial_number,
        location=payload.location,
        state_json="{}",
        metadata_json=json.dumps(payload.metadata or {}),
    )
    db.add(twin)
    db.commit()
    db.refresh(twin)
    return {"id": twin.id, "name": twin.name, "global_asset_id": twin.global_asset_id, "asset_type": twin.asset_type, "status": twin.status, "created_at": twin.created_at}


@app.get("/api/v1/twins", tags=["twins"])
def list_twins(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    twins = db.query(DigitalTwin).all()
    result = []
    for twin in twins:
        latest_reading = db.query(TelemetryRecord).filter(TelemetryRecord.twin_id == twin.id).order_by(TelemetryRecord.recorded_at.desc()).first()
        active_anomalies = db.query(AnomalyEvent).filter(AnomalyEvent.twin_id == twin.id, AnomalyEvent.is_resolved == False).count()
        result.append({
            "id": twin.id,
            "name": twin.name,
            "global_asset_id": twin.global_asset_id,
            "asset_type": twin.asset_type,
            "manufacturer": twin.manufacturer,
            "model": twin.model,
            "location": twin.location,
            "status": twin.status,
            "active_anomalies": active_anomalies,
            "last_telemetry": latest_reading.recorded_at if latest_reading else None,
            "submodel_count": len(twin.submodels),
            "created_at": twin.created_at,
        })
    return result


@app.get("/api/v1/twins/{twin_id}", tags=["twins"])
def get_twin(twin_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    twin = db.query(DigitalTwin).filter(DigitalTwin.id == twin_id).first()
    if not twin:
        raise HTTPException(status_code=404, detail="Twin not found")
    return {
        "id": twin.id,
        "name": twin.name,
        "global_asset_id": twin.global_asset_id,
        "asset_type": twin.asset_type,
        "asset_kind": twin.asset_kind,
        "description": twin.description,
        "manufacturer": twin.manufacturer,
        "model": twin.model,
        "serial_number": twin.serial_number,
        "location": twin.location,
        "status": twin.status,
        "current_state": json.loads(twin.state_json or "{}"),
        "metadata": json.loads(twin.metadata_json or "{}"),
        "submodels": [
            {
                "id": submodel.id,
                "submodel_id": submodel.submodel_id,
                "submodel_type": submodel.submodel_type,
                "semantic_id": submodel.semantic_id,
                "version": submodel.version,
                "elements": json.loads(submodel.elements_json or "[]"),
            }
            for submodel in twin.submodels
        ],
        "active_anomalies": db.query(AnomalyEvent).filter(AnomalyEvent.twin_id == twin_id, AnomalyEvent.is_resolved == False).count(),
        "created_at": twin.created_at,
        "updated_at": twin.updated_at,
    }


@app.put("/api/v1/twins/{twin_id}/state", tags=["twins"])
def update_twin_state(twin_id: int, payload: TwinStateUpdate, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    twin = db.query(DigitalTwin).filter(DigitalTwin.id == twin_id).first()
    if not twin:
        raise HTTPException(status_code=404, detail="Twin not found")
    previous_state = json.loads(twin.state_json or "{}")
    new_state = {**previous_state, **payload.state}
    delta = compute_state_delta(previous_state, new_state)
    state_hash = compute_state_hash(new_state)
    db.add(TwinStateSnapshot(twin_id=twin_id, state_json=json.dumps(new_state), state_hash=state_hash, change_source=payload.change_source, delta_json=json.dumps(delta)))
    twin.state_json = json.dumps(new_state)
    twin.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"twin_id": twin_id, "new_state": new_state, "state_hash": state_hash, "delta": delta, "properties_changed": len(delta)}


@app.post("/api/v1/twins/{twin_id}/submodels", tags=["twins"])
def add_submodel(twin_id: int, payload: TwinSubmodelCreate, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    twin = db.query(DigitalTwin).filter(DigitalTwin.id == twin_id).first()
    if not twin:
        raise HTTPException(status_code=404, detail="Twin not found")
    submodel_id = f"urn:sampo:sm:{payload.submodel_type.lower()}:{twin_id}:{int(datetime.now(timezone.utc).timestamp())}"
    submodel = TwinSubmodel(twin_id=twin_id, submodel_id=submodel_id, submodel_type=payload.submodel_type, semantic_id=payload.semantic_id, elements_json=json.dumps(payload.elements), version=payload.version)
    db.add(submodel)
    db.commit()
    db.refresh(submodel)
    return {"id": submodel.id, "submodel_id": submodel.submodel_id, "submodel_type": submodel.submodel_type, "semantic_id": submodel.semantic_id}


@app.get("/api/v1/twins/{twin_id}/state/history", tags=["twins"])
def state_history(twin_id: int, limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    snapshots = db.query(TwinStateSnapshot).filter(TwinStateSnapshot.twin_id == twin_id).order_by(TwinStateSnapshot.snapshot_at.desc()).limit(limit).all()
    return [{"id": snapshot.id, "state_hash": snapshot.state_hash, "change_source": snapshot.change_source, "delta": json.loads(snapshot.delta_json or "{}"), "snapshot_at": snapshot.snapshot_at} for snapshot in snapshots]


@app.post("/api/v1/telemetry/ingest", tags=["telemetry"])
def ingest_telemetry(payload: TelemetryIngest, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    twin = db.query(DigitalTwin).filter(DigitalTwin.id == payload.twin_id).first()
    if not twin:
        raise HTTPException(status_code=404, detail="Twin not found")

    readings = payload.readings
    if payload.mapping_id:
        mapping = db.query(SemanticMapping).filter(SemanticMapping.id == payload.mapping_id).first()
        if mapping:
            translated = []
            for reading in readings:
                mapped = apply_semantic_mapping(reading, mapping)
                for key, value in mapped.items():
                    translated.append({"property_name": key, "value": value, "unit": reading.get("unit")})
            readings = translated or readings

    ingested = []
    state_updates = {}
    anomalies_detected = []
    for reading in readings:
        property_name = reading.get("property_name") or reading.get("name") or reading.get("key", "unknown")
        value = reading.get("value") if "value" in reading else reading.get("val", 0)
        unit = reading.get("unit") or reading.get("u")
        try:
            value_numeric = float(value)
        except (TypeError, ValueError):
            value_numeric = None
        semantic_concept = AAS_SEMANTIC_CONCEPTS.get(property_name, {}).get("semantic_id")
        db.add(TelemetryRecord(twin_id=payload.twin_id, source_platform=payload.source_platform, source_schema=payload.source_schema, property_name=property_name, semantic_concept=semantic_concept, value_raw=str(value), value_numeric=value_numeric, unit=unit))
        db.flush()
        anomaly = None
        if value_numeric is not None:
            state_updates[property_name] = value_numeric
            anomaly = detect_anomalies_zscore(payload.twin_id, property_name, value_numeric, db)
            if anomaly:
                db.add(AnomalyEvent(twin_id=payload.twin_id, **anomaly))
                anomalies_detected.append(anomaly)
        ingested.append({"property": property_name, "value": value, "unit": unit, "anomaly": anomaly is not None})

    if state_updates:
        previous_state = json.loads(twin.state_json or "{}")
        new_state = {**previous_state, **state_updates}
        twin.state_json = json.dumps(new_state)
        twin.updated_at = datetime.now(timezone.utc)
        db.add(TwinStateSnapshot(twin_id=payload.twin_id, state_json=json.dumps(new_state), state_hash=compute_state_hash(new_state), change_source=f"telemetry:{payload.source_platform}", delta_json=json.dumps(compute_state_delta(previous_state, new_state))))

    db.commit()
    return {"twin_id": payload.twin_id, "ingested_count": len(ingested), "anomalies_detected": len(anomalies_detected), "readings": ingested, "anomalies": anomalies_detected}


@app.get("/api/v1/telemetry/{twin_id}", tags=["telemetry"])
def get_telemetry(twin_id: int, property_name: Optional[str] = None, hours: int = Query(24, ge=1, le=168), db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    query = db.query(TelemetryRecord).filter(TelemetryRecord.twin_id == twin_id, TelemetryRecord.recorded_at >= since)
    if property_name:
        query = query.filter(TelemetryRecord.property_name == property_name)
    records = query.order_by(TelemetryRecord.recorded_at.desc()).limit(500).all()
    return [{"id": record.id, "property_name": record.property_name, "value_raw": record.value_raw, "value_numeric": record.value_numeric, "unit": record.unit, "source_platform": record.source_platform, "semantic_concept": record.semantic_concept, "recorded_at": record.recorded_at} for record in records]


@app.post("/api/v1/semantic/mappings", tags=["semantic"])
def create_mapping(payload: SemanticMappingCreate, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    mapping = SemanticMapping(name=payload.name, source_standard=payload.source_standard, target_standard=payload.target_standard, description=payload.description, mappings_json=json.dumps(payload.mappings))
    db.add(mapping)
    db.commit()
    db.refresh(mapping)
    return {"id": mapping.id, "name": mapping.name, "source_standard": mapping.source_standard, "target_standard": mapping.target_standard, "rules_count": len(payload.mappings)}


@app.get("/api/v1/semantic/mappings", tags=["semantic"])
def list_mappings(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    mappings = db.query(SemanticMapping).filter(SemanticMapping.is_active == True).all()
    return [{"id": mapping.id, "name": mapping.name, "source_standard": mapping.source_standard, "target_standard": mapping.target_standard, "rules_count": len(json.loads(mapping.mappings_json or "[]")), "created_at": mapping.created_at} for mapping in mappings]


@app.post("/api/v1/semantic/translate", tags=["semantic"])
def translate_data(payload: SemanticTranslateRequest, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    mapping = db.query(SemanticMapping).filter(SemanticMapping.id == payload.mapping_id).first()
    if not mapping:
        raise HTTPException(status_code=404, detail="Mapping not found")
    result = apply_semantic_mapping(payload.source_data, mapping)
    enriched = {}
    for key, value in result.items():
        concept = AAS_SEMANTIC_CONCEPTS.get(key, {})
        enriched[key] = {"value": value, "semantic_id": concept.get("semantic_id"), "standard": concept.get("standard"), "recommended_unit": concept.get("unit")}
    return {"mapping_name": mapping.name, "source_standard": mapping.source_standard, "target_standard": mapping.target_standard, "translated_properties": len(result), "result": enriched}


@app.get("/api/v1/semantic/concepts", tags=["semantic"])
def list_semantic_concepts(_: User = Depends(get_current_user)):
    return {"standard": "IEC_CDD + AAS IDTA", "concepts_count": len(AAS_SEMANTIC_CONCEPTS), "concepts": AAS_SEMANTIC_CONCEPTS}


@app.get("/api/v1/anomalies", tags=["anomalies"])
def list_anomalies(twin_id: Optional[int] = None, severity: Optional[str] = None, resolved: bool = False, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    query = db.query(AnomalyEvent).filter(AnomalyEvent.is_resolved == resolved)
    if twin_id:
        query = query.filter(AnomalyEvent.twin_id == twin_id)
    if severity:
        query = query.filter(AnomalyEvent.severity == severity)
    events = query.order_by(AnomalyEvent.detected_at.desc()).limit(200).all()
    return [{"id": event.id, "twin_id": event.twin_id, "property_name": event.property_name, "anomaly_type": event.anomaly_type, "severity": event.severity, "current_value": event.current_value, "z_score": event.z_score, "expected_range_min": event.expected_range_min, "expected_range_max": event.expected_range_max, "description": event.description, "detected_at": event.detected_at} for event in events]


@app.patch("/api/v1/anomalies/{anomaly_id}/resolve", tags=["anomalies"])
def resolve_anomaly(anomaly_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    anomaly = db.query(AnomalyEvent).filter(AnomalyEvent.id == anomaly_id).first()
    if not anomaly:
        raise HTTPException(status_code=404, detail="Anomaly not found")
    anomaly.is_resolved = True
    db.commit()
    return {"anomaly_id": anomaly_id, "resolved": True}


@app.post("/api/v1/sync/trigger/{twin_id}", tags=["sync"])
def trigger_sync(twin_id: int, payload: SyncTriggerRequest, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    twin = db.query(DigitalTwin).filter(DigitalTwin.id == twin_id).first()
    if not twin:
        raise HTTPException(status_code=404, detail="Twin not found")
    state = json.loads(twin.state_json or "{}")
    properties_to_sync = payload.properties or list(state.keys())
    sync_payload = {key: state[key] for key in properties_to_sync if key in state}
    payload_hash = hashlib.sha256(json.dumps(sync_payload, sort_keys=True).encode()).hexdigest()
    success = random.Random().random() > 0.05
    event = SyncEvent(
        twin_id=twin_id,
        target_platform=payload.target_platform,
        sync_type=payload.sync_type,
        status="completed" if success else "failed",
        properties_synced=len(sync_payload) if success else 0,
        errors_count=0 if success else 1,
        payload_hash=payload_hash,
        error_details=None if success else "Connection timeout to target platform",
        completed_at=datetime.now(timezone.utc),
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return {"sync_event_id": event.id, "twin_id": twin_id, "target_platform": payload.target_platform, "status": event.status, "properties_synced": event.properties_synced, "payload_hash": payload_hash, "completed_at": event.completed_at}


@app.get("/api/v1/sync/events", tags=["sync"])
def list_sync_events(twin_id: Optional[int] = None, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    query = db.query(SyncEvent)
    if twin_id:
        query = query.filter(SyncEvent.twin_id == twin_id)
    events = query.order_by(SyncEvent.started_at.desc()).limit(100).all()
    return [{"id": event.id, "twin_id": event.twin_id, "target_platform": event.target_platform, "sync_type": event.sync_type, "status": event.status, "properties_synced": event.properties_synced, "payload_hash": event.payload_hash, "started_at": event.started_at, "completed_at": event.completed_at} for event in events]


@app.get("/api/v1/dashboard", tags=["dashboard"])
def dashboard(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    twins = db.query(DigitalTwin).all()
    recent_syncs = db.query(SyncEvent).order_by(SyncEvent.started_at.desc()).limit(5).all()
    return {
        "total_twins": len(twins),
        "active_twins": sum(1 for twin in twins if twin.status == TwinStatus.active),
        "total_telemetry_records": db.query(TelemetryRecord).count(),
        "active_anomalies": db.query(AnomalyEvent).filter(AnomalyEvent.is_resolved == False).count(),
        "semantic_mappings": db.query(SemanticMapping).filter(SemanticMapping.is_active == True).count(),
        "semantic_concepts": len(AAS_SEMANTIC_CONCEPTS),
        "recent_syncs": [{"id": sync.id, "twin_id": sync.twin_id, "target_platform": sync.target_platform, "status": sync.status, "started_at": sync.started_at} for sync in recent_syncs],
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/health", tags=["system"])
def health(db: Session = Depends(get_db)):
    return {
        "status": "ok",
        "service": "dao-digital-twin-bridge",
        "version": "1.0.0",
        "dao_node": "opp_f6aaccf54a",
        "total_twins": db.query(DigitalTwin).count(),
        "telemetry_records": db.query(TelemetryRecord).count(),
        "active_anomalies": db.query(AnomalyEvent).filter(AnomalyEvent.is_resolved == False).count(),
        "aas_semantic_concepts": len(AAS_SEMANTIC_CONCEPTS),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
