FROM freqtradeorg/freqtrade:2026.11@sha256:ee69075f99d261fb16f8c2ff5f39d1bdc38b3ef0f648ac135fa0d3505fbafc71
USER root
RUN install -d -o ftuser -g ftuser /report
COPY cryptrading/strategy.py /opt/ct/signals.py
COPY integrations/freqtrade/config.json /opt/ct/config.json
COPY integrations/freqtrade/CrypTradingCross.py /opt/ct/strategies/
ENV PYTHONPATH=/opt/ct OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
USER ftuser
CMD ["trade", "--config", "/opt/ct/config.json", "--strategy-path", "/opt/ct/strategies", "--strategy", "CrypTradingCross", "--db-url", "sqlite:////freqtrade/user_data/simulation.sqlite"]
