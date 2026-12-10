// The admin API needs the server's ADMIN_TOKEN. It is asked for on the first
// refused request and kept for this browser tab only (sessionStorage).
const ADMIN_TOKEN_KEY = 'nightmarket.adminToken';

function readAdminToken() {
    try { return sessionStorage.getItem(ADMIN_TOKEN_KEY) || ''; } catch (e) { return ''; }
}

function storeAdminToken(token) {
    try {
        if (token) sessionStorage.setItem(ADMIN_TOKEN_KEY, token);
        else sessionStorage.removeItem(ADMIN_TOKEN_KEY);
    } catch (e) { /* storage blocked: the token is asked for again next time */ }
}

const API = {
    async send(method, url, data, token) {
        const headers = { 'Content-Type': 'application/json' };
        if (token) headers['Authorization'] = 'Bearer ' + token;
        const options = { method, headers };
        if (data) options.body = JSON.stringify(data);
        const res = await fetch(url, options);
        let json = {};
        try { json = await res.json(); } catch (e) { /* non-JSON error page */ }
        return { res, json };
    },

    async request(method, url, data = null) {
        let token = readAdminToken();
        let { res, json } = await API.send(method, url, data, token);
        if (res.status === 401) {
            storeAdminToken('');
            token = (window.prompt(token ? 'Admin token was refused. Enter the admin token:' : 'Enter the admin token:') || '').trim();
            if (token) {
                storeAdminToken(token);
                ({ res, json } = await API.send(method, url, data, token));
                if (res.status === 401) storeAdminToken('');
            }
        }
        if (!res.ok) throw new Error(json.message || json.error || `HTTP ${res.status}`);
        return json;
    },

    get: (url) => API.request('GET', url),
    post: (url, data) => API.request('POST', url, data),
    put: (url, data) => API.request('PUT', url, data),
    delete: (url) => API.request('DELETE', url),

    npcs: {
        getAll: () => API.get('/api/admin/npcs'),
        create: (data) => API.post('/api/admin/npcs', data),
        update: (id, data) => API.put(`/api/admin/npcs/${id}`, data),
        delete: (id) => API.delete(`/api/admin/npcs/${id}`)
    },

    dialogue: {
        getNodes: (npcId) => API.get(`/api/admin/dialogue-nodes?npc_id=${npcId}`),
        createNode: (data) => API.post('/api/admin/dialogue-nodes', data),
        updateNode: (id, data) => API.put(`/api/admin/dialogue-nodes/${id}`, data),
        deleteNode: (id) => API.delete(`/api/admin/dialogue-nodes/${id}`),
        getDialogue: (nodeId) => API.get(`/api/admin/dialogues/${nodeId}`),
        updateDialogue: (nodeId, data) => API.put(`/api/admin/dialogues/${nodeId}`, data),
        getOptions: (nodeId) => API.get(`/api/admin/options/${nodeId}`),
        createOption: (nodeId, data) => API.post(`/api/admin/options/${nodeId}`, data),
        updateOption: (id, data) => API.put(`/api/admin/options/${id}`, data),
        deleteOption: (id) => API.delete(`/api/admin/options/${id}`)
    },

    vendors: {
        getAll: () => API.get('/api/admin/vendors'),
        create: (data) => API.post('/api/admin/vendors', data),
        update: (id, data) => API.put(`/api/admin/vendors/${id}`, data),
        delete: (id) => API.delete(`/api/admin/vendors/${id}`),
        getItems: (vendorId) => API.get(`/api/admin/items/${vendorId}`),
        createItem: (vendorId, data) => API.post(`/api/admin/items/${vendorId}`, data),
        updateItem: (id, data) => API.put(`/api/admin/items/${id}`, data),
        deleteItem: (id) => API.delete(`/api/admin/items/${id}`)
    },

    model: {
        translate: (id, data) => API.post(`/api/admin/model/translate/${id}`, data),
        tts: (id, data) => API.post(`/api/admin/model/tts/${id}`, data)
    }
};
