# The web server with the built website inside. Run "npm run build" first: it makes dist/.
FROM golang:1.27.5-alpine@sha256:8a75a689dd0c842764e6df05ff6d8a06fd2c2824f3668352f747bef28e6b39fa AS build
WORKDIR /src
COPY caddy/go.mod caddy/go.sum ./
RUN go mod download # checked against go.sum
COPY caddy/main.go .
RUN CGO_ENABLED=0 go build -trimpath -ldflags "-s -w" -o /caddy . \
    && mkdir -p /empty

# No shell and no packages: only certificates, time zones and an unprivileged user (65532)
FROM gcr.io/distroless/static-debian13:nonroot@sha256:8ce6dd87e9823c5b48dcfb2c8604714ccb351ce59607327bcc4957448da279b5
ENV XDG_DATA_HOME=/data XDG_CONFIG_HOME=/config
COPY --from=build /caddy /usr/bin/caddy
COPY --from=build --chown=65532:65532 /empty /data
COPY Caddyfile /etc/caddy/Caddyfile
COPY dist /srv
CMD ["/usr/bin/caddy", "run", "--config", "/etc/caddy/Caddyfile"]
