# Nova Analyst - Kaggle notebook 02: benchmark free models on the eval set (CPU only)
# Add Kaggle Secrets first: GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY (Add-ons -> Secrets),
# and turn ON "Internet" in the notebook settings.
import os, subprocess
from kaggle_secrets import UserSecretsClient

secrets = UserSecretsClient()
for k in ["GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY"]:
    try:
        os.environ[k] = secrets.get_secret(k)
    except Exception:
        print("Secret not set (provider will be skipped):", k)

subprocess.run("git clone --depth 1 -b v2 https://github.com/shravanpadhar/Nova_Anayst.git", shell=True, check=True)
os.chdir("Nova_Anayst")
subprocess.run("pip install -q -r requirements.txt", shell=True, check=True)
subprocess.run(
    "python -m backend.evals.run --dataset demo --providers gemini,groq,openrouter "
    "--max-questions 12 --per-provider-max openrouter=5 --sleep 8 "
    "--out /kaggle/working/latest.json",
    shell=True, check=True,
)
print(open("/kaggle/working/latest.json").read()[:2000])
