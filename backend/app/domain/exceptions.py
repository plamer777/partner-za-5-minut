"""Domain exceptions mapped to HTTP statuses at the API boundary."""


class NotFoundError(Exception):
    """Запрошенная сущность не найдена (ниша, пара ниш, предложение)."""


class ExternalServiceError(Exception):
    """Внешний сервис недоступен или вернул ошибку (геокодер, Overpass)."""
