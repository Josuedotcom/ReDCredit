class DominioError(Exception):
    """Base para todas las excepciones de dominio (AD-7)."""


class CredencialesInvalidasError(DominioError):
    """Login desconocido o password incorrecta.

    Mensaje siempre genérico: nunca revela cuál de los dos campos falló.
    """


class NoAutenticadoError(DominioError):
    """Falta el header Authorization, o el token es inválido/expiró."""


class CedulaDuplicadaError(DominioError):
    """Ya existe un Cliente con esa cédula (en create, o en edit hacia una
    cédula que pertenece a otro Cliente)."""


class ClienteNoEncontradoError(DominioError):
    """No existe ningún Cliente con el id solicitado (edit hacia un id inexistente)."""


class ComisionInvalidaError(DominioError):
    """Los tres porcentajes de una ConfiguracionComision no suman exactamente 100."""


class ConfiguracionComisionNoEncontradaError(DominioError):
    """No existe ninguna ConfiguracionComision vigente todavía (tabla vacía en GET)."""


class PagoExcedeSaldoTotalError(DominioError):
    """El monto del pago supera lo que falta por pagar del Credito completo
    (saldo restante de todas las cuotas posteriores + mora de la cuota
    actual) -- se dispara ANTES de escribir nada: ni un Pago se inserta, ni
    una CuotaProgramada se elimina (nunca una escritura parcial)."""


class CreditoYaPagadoError(DominioError):
    """No queda ninguna CuotaProgramada con saldo_pendiente > 0 -- todas las
    cuotas del Cronograma ya están cubiertas. También cubre un credito_id
    inexistente: el Cronograma vacío produce el mismo resultado (ninguna
    CuotaProgramada referencia jamás un Credito que no existe), y el spec no
    distingue los dos casos con un error separado."""


class CreditoNoEncontradoError(DominioError):
    """No existe ningún Credito con el id solicitado -- cambio manual de estado
    (PATCH /creditos/{id}/estado) hacia un id inexistente, o credito_anterior_id
    que no existe al crear un refinanciamiento (Historia 7)."""


class EstadoInvalidoError(DominioError):
    """El nuevo_estado de un cambio manual no es REFINANCIADO ni INACTIVO
    (FR-16) -- el motor automático nunca asigna otro valor que ACTIVO/ATRASADO/
    TERMINADO, así que cualquier otro valor en un cambio manual es siempre una
    entrada de usuario inválida."""


class FormatoExtractoInvalidoError(DominioError):
    """El `formato` de un Extracto no es exactamente uno de {pdf, excel, captura}
    (Historia 8) -- se dispara ANTES de cualquier trabajo de generación: ningún
    ExtractoGenerado se persiste, ningún archivo se renderiza."""
