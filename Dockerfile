FROM python:3.10-slim

RUN mkdir -p /workspace && chmod -R 777 /workspace
WORKDIR /workspace

# Install git (needed for your repo operations)
RUN apt-get update && apt-get install -y git && rm -rf /var/lib/apt/lists/*
RUN git config --global user.name "Automated Bot" \
 && git config --global user.email "bot@example.com"

# Copy your app code into workspace
COPY . /workspace

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Expose port
EXPOSE 7860

# Start the app
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "7860"]