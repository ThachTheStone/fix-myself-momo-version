import os

# Tests must not depend on the developer's local .env (feature flags, model names, URLs).
# LiteLLM loads .env into the process environment unless it runs in production mode.
os.environ["LITELLM_MODE"] = "PRODUCTION"

from app.config import Settings

Settings.model_config["env_file"] = None
