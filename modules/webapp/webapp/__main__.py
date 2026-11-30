"""`python -m webapp` 或 `run-webapp` 启动本地开发服务器。"""

import uvicorn


def main() -> None:
    uvicorn.run("webapp.main:app", host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
