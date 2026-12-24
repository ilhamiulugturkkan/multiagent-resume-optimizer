# Caddy with the built website inside. Run "npm run build" first: it makes dist/.
FROM caddy:2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0

# The binary carries a special right to open port 80, and won't start in a container without
# capabilities. Docker already lets any user open low ports, so it isn't needed.
RUN setcap -r /usr/bin/caddy \
    && adduser -S -u 10002 -H -s /sbin/nologin web \
    && chown -R 10002 /data /config

COPY Caddyfile /etc/caddy/Caddyfile
COPY dist /srv

USER 10002
