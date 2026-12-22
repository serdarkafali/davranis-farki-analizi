FROM python:3.12-slim
RUN pip install --no-cache-dir dnslib==0.9.25 cryptography==43.0.1
COPY kurallar.py sahte_ag.py /app/
WORKDIR /app
EXPOSE 53/udp 80 443
CMD ["python", "-u", "sahte_ag.py"]
