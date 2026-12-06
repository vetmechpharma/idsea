# Event SEO activation

Deploy and validate the backend and frontend before changing Nginx. This is metadata rendering, not full server-side React rendering.

1. Confirm an existing public event ID or slug from GET /api/public/events.
2. Run curl -fsS http://127.0.0.1:8003/api/public/event-page/EVENT_ID and inspect title, canonical, OG image and application/ld+json. Confirm the SPA script assets still exist. Check a nonexistent event returns 404.
3. Inspect sudo nginx -T and resolve duplicate IDSEA server blocks before modifying the active HTTPS server. Do not overwrite other websites or SSL configuration. Back up the active IDSEA configuration outside sites-enabled.
4. Add only the event location block from deploy/nginx-idsea.conf to the active HTTPS IDSEA server. Keep the existing /api/, uploads, static assets and SPA locations. Check sudo nginx -t; reload only on success. If failure, restore the backup.
5. Verify curl -fsS https://idsea.in/events/EVENT_ID returns unique metadata and canonical slug, and the same page renders in a browser. Verify /events, /events/EVENT_ID/register, homepage, membership, hidden event 404, and other VPS apps. Use social platform preview tools to check external caches.
6. If errors occur, remove the new location block, run nginx -t and reload. Existing client-rendered event pages continue using the SPA fallback.

No production Nginx modification is performed by this change. Search indexing, rich results and social platform refresh are not guaranteed.
