# Atlas dashboard

The Angular front end for Atlas. See the [main README](../README.md) for full setup.

```bash
npm install
npm start                     # http://localhost:4200, needs the Atlas API on port 8000
npm test -- --watch=false
npm run build
```

`/api` is forwarded to the Python API by `proxy.conf.json`, including the WebSocket used for live answers.
