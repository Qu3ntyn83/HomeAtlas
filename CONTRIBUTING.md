# Mitarbeiten

```bash
pip install -r requirements.txt httpx pytest
python -m pytest -q tests/

# Oberfläche im Browser
pip install playwright && playwright install chromium
python -m pytest tests_ui -c tests_ui/pytest.ini -q
```

Die Tests laufen gegen nachgebildete Dienste (`tests/mock_services.py`) und brauchen keine echten Geräte.

- Neue Anbindungen lesen nur. Schreiben kommt höchstens hinter einen eigenen Haken und mit Eintrag im Protokoll.
- Die Oberfläche kommt ohne Build-Schritt aus. Wie die Module zusammenhängen, steht im [README](README.md#aufbau-der-oberfläche).
- In Testdaten, Screenshots und Issues keine Zugangsdaten, Adressen oder Hostnamen aus dem eigenen Netz.
- Sichtbare Änderungen im `CHANGELOG.md` und in der `FEATURES.md` eintragen und `VERSION` in `app/main.py` erhöhen.
