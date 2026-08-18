from dataclasses import dataclass


@dataclass(frozen=True)
class Cliente:
    """Persona identificada de forma única por cédula, sujeta de Créditos (Story 4)."""

    id: int
    codigo: str
    nombre_apellidos: str
    cedula: str
    direccion: str
    telefono: str
