FROM freqtradeorg/freqtrade:2026.11@sha256:a12ed0f7fa242f963a55bd3e55bc261f225f9cad9ee6164965ab8d45e3060837
USER root
RUN install -d -o ftuser -g ftuser /report
COPY cryptrading/strategy.py /opt/ct/signals.py
COPY integrations/freqtrade/config.json /opt/ct/config.json
COPY integrations/freqtrade/CrypTradingCross.py /opt/ct/strategies/
ENV PYTHONPATH=/opt/ct OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
USER ftuser
CMD ["trade", "--config", "/opt/ct/config.json", "--strategy-path", "/opt/ct/strategies", "--strategy", "CrypTradingCross", "--db-url", "sqlite:////freqtrade/user_data/simulation.sqlite"]
