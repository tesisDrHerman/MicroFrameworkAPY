import http from 'k6/http';
import { check } from 'k6';

const VUS = __ENV.VUS ? parseInt(__ENV.VUS, 10) : 100;
const WARMUP_DURATION = __ENV.WARMUP || '5s';
const WARMUP_SECS = parseInt(WARMUP_DURATION, 10) || 5;
const DURATION = __ENV.DURATION || '25s';
const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:4201';

http.setResponseCallback(http.expectedStatuses(200, 201, 404));

export const options = {
  scenarios: {
    warmup: {
      executor: 'constant-vus',
      vus: Math.min(20, VUS),
      duration: `${WARMUP_SECS}s`,
      startTime: '0s',
      tags: { phase: 'warmup' },
      exec: 'warmup',
    },
    measure: {
      executor: 'constant-vus',
      vus: VUS,
      duration: DURATION,
      startTime: `${WARMUP_SECS + 1}s`,
      tags: { phase: 'measure' },
    },
  },
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
};

export function warmup() {
  const oid = Math.floor(Math.random() * 100) + 1;
  const response = http.get(`${BASE_URL}/api/orders/get?id=${oid}`);
  check(response, { 'warmup GET finds a seeded order': (r) => r && r.status === 200 });
}

export default function () {
  const jsonHeaders = { headers: { 'Content-Type': 'application/json' } };
  const createPayload = {
    user_id: Math.floor(Math.random() * 1000) + 1,
    category_id: Math.floor(Math.random() * 50) + 1,
    total_amount: 149.95,
    status: 'confirmed',
  };
  const rPost = http.post(
    `${BASE_URL}/api/orders/post`,
    JSON.stringify(createPayload),
    jsonHeaders
  );
  const postOk = check(rPost, {
    'POST creates an order (200/201)': (r) => r && (r.status === 200 || r.status === 201),
  });
  if (!postOk) return;

  const createdId = rPost.json('id');
  const validId = check(createdId, {
    'POST returns the created order ID': (id) => Number.isInteger(id) && id > 0,
  });
  if (!validId) return;

  const getOrder = () => http.get(`${BASE_URL}/api/orders/get?id=${createdId}`);
  const extractOrder = (response) => {
    const body = response.json();
    return Array.isArray(body) ? body[0] : body;
  };

  const rGetCreated = getOrder();
  const createdOrder = rGetCreated.status === 200 ? extractOrder(rGetCreated) : null;
  check(rGetCreated, {
    'GET retrieves the created order': (r) =>
      r && r.status === 200 && createdOrder && Number(createdOrder.id) === createdId &&
      createdOrder.status === createPayload.status,
  });

  const putPayload = {
    ...createPayload,
    total_amount: 299.95,
    status: 'shipped',
  };
  const rPut = http.put(
    `${BASE_URL}/api/orders/put?id=${createdId}`,
    JSON.stringify(putPayload),
    jsonHeaders
  );
  check(rPut, { 'PUT replaces the order (200)': (r) => r && r.status === 200 });

  const rGetPut = getOrder();
  const updatedOrder = rGetPut.status === 200 ? extractOrder(rGetPut) : null;
  check(rGetPut, {
    'GET observes the PUT replacement': (r) =>
      r && r.status === 200 && updatedOrder &&
      updatedOrder.status === putPayload.status &&
      Number(updatedOrder.total_amount) === putPayload.total_amount,
  });

  const patchedStatus = 'delivered';
  const rPatch = http.patch(
    `${BASE_URL}/api/orders/patch?id=${createdId}`,
    JSON.stringify({ status: patchedStatus }),
    jsonHeaders
  );
  check(rPatch, { 'PATCH partially updates the order (200)': (r) => r && r.status === 200 });

  const rGetPatch = getOrder();
  const patchedOrder = rGetPatch.status === 200 ? extractOrder(rGetPatch) : null;
  check(rGetPatch, {
    'GET observes PATCH and preserves other fields': (r) =>
      r && r.status === 200 && patchedOrder &&
      patchedOrder.status === patchedStatus &&
      Number(patchedOrder.total_amount) === putPayload.total_amount,
  });

  const rDelete = http.del(`${BASE_URL}/api/orders/delete?id=${createdId}`);
  check(rDelete, { 'DELETE removes the order (200)': (r) => r && r.status === 200 });

  const rGetDeleted = getOrder();
  check(rGetDeleted, {
    'GET returns 404 after DELETE': (r) => r && r.status === 404,
  });
}
