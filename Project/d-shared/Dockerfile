FROM python:3.13.18-slim@sha256:ae14d4ce8771606477a81446e7ef429edd6762305fc50c84507c1041fa8285d1
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
RUN pip install --no-cache-dir uv==0.13.7
WORKDIR /service
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev
COPY app ./app
COPY --from=classroom_assets /app/classroom-applications.js /app/approver-dashboard.js /app/room-picker.js ./classroom-ui/
COPY --from=classroom_assets /preview/classroom-applications.css /preview/approver-dashboard.css ./classroom-ui/
COPY migrations ./migrations
COPY seeds ./seeds
COPY alembic.ini ./
RUN useradd --create-home campus && chown -R campus:campus /service
USER campus
EXPOSE 8000
CMD ["uv", "run", "--no-sync", "uvicorn", "app.main:application", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
