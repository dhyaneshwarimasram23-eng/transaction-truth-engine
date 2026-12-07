import os


class Settings:

    APP_NAME = os.getenv(
        "APP_NAME",
        "Transaction Truth Engine"
    )

    APP_VERSION = "0.1.0"

    API_PREFIX = "/api/v1"

    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")


settings = Settings()