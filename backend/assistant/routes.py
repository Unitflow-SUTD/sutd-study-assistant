from fastapi import Body, FastAPI
from fastapi.responses import JSONResponse
from typing import Any

from .service import AssistantError


def register_assistant_routes(app: FastAPI, assistant, output_directory):
    @app.exception_handler(AssistantError)
    async def assistant_error(_request, error):
        return JSONResponse({"detail": str(error)}, status_code=400)

    @app.get("/api/assistant/state")
    def state():
        return assistant.snapshot()

    @app.patch("/api/assistant/settings")
    def settings(data: Any = Body(...)):
        # Service validation returns a fixed error instead of echoing sensitive request input.
        return assistant.settings(data)

    @app.post("/api/assistant/demo")
    def demo():
        return assistant.demo()

    @app.post("/api/assistant/analyze")
    def analyze(data: dict = Body(...)):
        source_id = data.get("id")
        if not isinstance(source_id, str) or len(source_id) != 64:
            raise AssistantError("请指定已导入的来源。")
        return assistant.analyze(source_id)

    @app.post("/api/assistant/mail/import")
    def import_mail(data: Any = Body(...)):
        return assistant.import_mail(data)

    @app.get("/api/assistant/materials")
    def materials():
        from .materials import list_materials
        return list_materials(output_directory())

    @app.post("/api/assistant/materials/import")
    def import_material(data: dict = Body(...)):
        relative_path = data.get("relativePath")
        if not isinstance(relative_path, str) or not relative_path:
            raise AssistantError("请选择一个资料文件。")
        try:
            return assistant.import_material(output_directory(), relative_path)
        except ValueError as error:
            raise AssistantError(str(error)) from None
