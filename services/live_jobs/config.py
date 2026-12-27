"""Public-job provider configuration without retaining or exposing secrets."""
import os


def adzuna_credentials(environ=None, secrets=None):
    environ = os.environ if environ is None else environ
    secrets = {} if secrets is None else secrets

    def configured_value(source, key):
        value = source.get(key)
        return str(value).strip() if value is not None else ""

    app_id = configured_value(environ, "ADZUNA_APP_ID") or configured_value(secrets, "ADZUNA_APP_ID")
    app_key = configured_value(environ, "ADZUNA_APP_KEY") or configured_value(secrets, "ADZUNA_APP_KEY")
    return app_id, app_key
