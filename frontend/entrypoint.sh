#!/bin/sh
if [ "$NEXT_MODE" = "development" ]; then
  exec npm run dev
else
  exec node server.js
fi
