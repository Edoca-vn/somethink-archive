# Postgres 16 (alpine) + pgvector compiled from source.
# Giu nen alpine de volume pgdata PG16 tuong thich, cung libc (khong lo collation).
# with_llvm=no: bo bitcode JIT -> ne lech phien ban clang/llvm cua base image; chi can build-base + git.
# Anh huong do chinh xac: khong; toc do ham khoang cach vector: khong dang ke.
FROM postgres:16-alpine

ARG PGVECTOR_TAG=v0.8.0

RUN set -eux; \
    apk add --no-cache --virtual .build-deps build-base git; \
    git clone --branch "$PGVECTOR_TAG" --depth 1 https://github.com/pgvector/pgvector.git /tmp/pgvector; \
    cd /tmp/pgvector; \
    make with_llvm=no; \
    make with_llvm=no install; \
    cd /; \
    rm -rf /tmp/pgvector; \
    apk del .build-deps
