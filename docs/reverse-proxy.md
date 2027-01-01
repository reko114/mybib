# Reverse Proxy & HTTPS

mybib beendet **kein TLS** selbst. Der Container lauscht intern auf Port `8000`; `setup.sh` veröffentlicht ihn standardmäßig auf Host-Port `8080` (`MYBIB_HOST_PORT`). Für HTTPS (und damit für Passkeys im Netzwerk) wird ein Reverse Proxy vor den Container gesetzt.

## Wichtig: `MYBIB_PUBLIC_URL`

In `/opt/mybib/config/.env` die externe URL eintragen und den Container neu starten:

```env
MYBIB_PUBLIC_URL=https://bib.example.org
```

- Die URL bestimmt die WebAuthn-Relying-Party (Domain) und die erlaubte Origin für Passkeys.
- Bei `https://` setzt die App das Session-Cookie mit `Secure`.
- `http://localhost:8000` ist nur für lokale Tests geeignet; Passkeys funktionieren nur im Secure Context (HTTPS oder localhost).

## Caddy (Beispiel)

```caddyfile
bib.example.org {
    reverse_proxy 127.0.0.1:8080
}
```

Caddy besorgt TLS-Zertifikate automatisch und leitet die üblichen Header weiter.

## nginx (Beispiel)

```nginx
server {
    listen 443 ssl;
    http2 on;
    server_name bib.example.org;

    ssl_certificate     /etc/ssl/certs/bib.example.org.crt;
    ssl_certificate_key /etc/ssl/private/bib.example.org.key;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

## Traefik (Beispiel, Labels)

```yaml
labels:
  - "traefik.enable=true"
  - "traefik.http.routers.mybib.rule=Host(`bib.example.org`)"
  - "traefik.http.routers.mybib.entrypoints=websecure"
  - "traefik.http.routers.mybib.tls.certresolver=letsencrypt"
  - "traefik.http.services.mybib.loadbalancer.server.port=8000"
```

## Hinweise

- Der Port `8080` sollte nur von localhost erreichbar sein, wenn der Proxy auf derselben Maschine läuft (z. B. Firewall/`-p 127.0.0.1:8080:8000`).
- WebAuthn prüft Origin und RP-ID exakt: `MYBIB_PUBLIC_URL` muss der URL im Browser entsprechen (Schema, Hostname, ggf. Port).
- Keine TLS-Zertifikate im Container oder in `/opt/mybib/data` ablegen; Zertifikatsverwaltung bleibt Aufgabe des Reverse Proxys.
- Der Entwurf vertraut Forwarded-Headern nicht automatisch; die App verwendet ausschließlich `MYBIB_PUBLIC_URL`.
