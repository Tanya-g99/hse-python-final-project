from fastapi import FastAPI

app = FastAPI(title="Интернет-магазин")


@app.get("/health")
async def health():
    return {"status": "ok"}
