"""
Schémas Pydantic v2 pour l'API cobaye.
Définit les modèles User, Product et Order utilisés dans toute la plateforme.
"""

from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, EmailStr, Field


class User(BaseModel):
    """Modèle représentant un utilisateur de la plateforme."""
    id: int = Field(..., description="Identifiant unique de l'utilisateur")
    name: str = Field(..., description="Nom complet")
    email: str = Field(..., description="Adresse email")
    created_at: datetime = Field(..., description="Date de création du compte")

    model_config = {"from_attributes": True}


class UserCreate(BaseModel):
    """Payload pour la création d'un utilisateur."""
    name: str = Field(..., min_length=2, description="Nom complet")
    email: str = Field(..., description="Adresse email valide")


class Product(BaseModel):
    """Modèle représentant un produit du catalogue."""
    id: int = Field(..., description="Identifiant unique du produit")
    name: str = Field(..., description="Nom du produit")
    price: float = Field(..., gt=0, description="Prix en euros")
    stock: int = Field(..., ge=0, description="Quantité en stock")

    model_config = {"from_attributes": True}


class OrderStatus(str, Enum):
    """Statuts possibles d'une commande."""
    PENDING = "pending"
    CONFIRMED = "confirmed"
    SHIPPED = "shipped"
    CANCELLED = "cancelled"


class Order(BaseModel):
    """Modèle représentant une commande passée."""
    order_id: int = Field(..., description="Identifiant unique de la commande")
    user_id: int = Field(..., description="ID de l'utilisateur")
    product_id: int = Field(..., description="ID du produit commandé")
    quantity: int = Field(..., gt=0, description="Quantité commandée")
    total_price: float = Field(..., gt=0, description="Prix total de la commande")
    status: OrderStatus = Field(default=OrderStatus.PENDING, description="Statut de la commande")
    timestamp: datetime = Field(..., description="Date et heure de la commande")

    model_config = {"from_attributes": True}


class CheckoutPayload(BaseModel):
    """Payload pour passer une commande."""
    user_id: int = Field(..., description="ID de l'utilisateur")
    product_id: int = Field(..., description="ID du produit")
    quantity: int = Field(..., gt=0, description="Quantité souhaitée")


class HealthResponse(BaseModel):
    """Réponse du endpoint /health."""
    status: str
    version: str
    uptime_seconds: float

    model_config = {"from_attributes": True}
