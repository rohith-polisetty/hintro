from pydantic import BaseModel


class Settings(BaseModel):
    app_name: str = "Smart Airport Ride Pooling Backend"
    database_url: str = "sqlite:///./airport_pooling.db"
    base_fare: float = 120.0
    per_km_rate: float = 18.0
    luggage_fee: float = 20.0
    peak_hour_multiplier: float = 1.25
    congestion_multiplier: float = 1.1


settings = Settings()
