# La vida no reparteix igual

Joc del Model B per a una sessió d’interculturalitat. Cada equip comparteix un dispositiu. Per a 35–40 alumnes, feu 7–8 equips.

## Joc local

Cal Python 3, sense dependències externes. Descomprimiu el fitxer i, en un terminal obert en aquesta carpeta, executeu `python server.py` (Windows també admet `py server.py`; a macOS i Linux, `python3 server.py`).

Obriu http://localhost:8000/docent i creeu una partida. Per jugar des de diversos dispositius, connecteu-los a la mateixa xarxa local i feu-los obrir l'adreça IPv4 del vostre ordinador seguida de :8000. Per exemple, `http://192.168.1.23:8000`. L'adreça anterior és un exemple. Consulteu l'adreça real a la configuració de xarxa, i compartiu el codi de la sala. El tallafoc i la xarxa han de permetre la connexió entre els dispositius. Mantingueu obert el terminal durant tota la partida.

Si la xarxa d'aula aïlla els dispositius, obriu el material de contingència grupal a l'ordinador del projector.

## Desplegament a Render

Servei web Python amb pla Free. Build: `python -m py_compile server.py`. Start: `python server.py`. Comprovació: `/health`. La partida es guarda temporalment en memòria i es perd si el procés es reinicia. La docent conserva el control mitjançant la sessió del navegador amb què ha creat la sala.

Les puntuacions són una simulació pedagògica. Els personatges i els retrats són ficticis.
