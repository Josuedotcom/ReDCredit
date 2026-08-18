from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Comprobante:
    """Referencia ligera a una imagen de comprobante ya guardada por el
    cliente en su propio disco -- AD-8: el backend nunca toca los bytes de
    la imagen, solo persiste la ruta relativa que el cliente ya escribió.

    Siempre atado al primer Pago que produce una llamada a RegistrarPago
    (Design Notes paso 7) -- un evento de pago tiene un solo comprobante,
    sin importar cuántas filas de Pago genere la asignación.

    `id`/`pago_id` en una instancia todavía no persistida son placeholders
    (0) -- mismo patrón que Pago.id. `fecha_subida` es un placeholder
    (datetime.min) antes de persistir; el valor real lo asigna la base de
    datos (server_default), igual que Credito.creado_en.
    """

    id: int
    pago_id: int
    ruta_archivo: str
    fecha_subida: datetime
