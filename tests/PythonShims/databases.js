// MIT License
// Copyright (c) 2026 Quantrosoft Pte. Ltd.
//
// Permission is hereby granted, free of charge, to any person obtaining a copy
// of this software and associated documentation files (the "Software"), to deal
// in the Software without restriction, including without limitation the rights
// to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
// copies of the Software, and to permit persons to whom the Software is
// furnished to do so, subject to the following conditions:
//
// The above copyright notice and this permission notice shall be included in all
// copies or substantial portions of the Software.
//
// THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
// IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
// FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
// AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
// LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
// OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
// SOFTWARE.
// What a program may ask of its databases (js/live_data.js): run by test_exchange_js.py inside the layer, which reads its last line.
const assert = require('assert'), out = [];
const is = (a, b, n) => { const x = JSON.stringify(a), y = JSON.stringify(b); out.push((x === y ? 'ok   ' : 'FAIL ') + n + (x === y ? '' : ' ' + x + ' not ' + y)); };
const turn = async (n, f) => { try { await f(); } catch (e) { out.push('FAIL ' + n + ' threw ' + (e.stack || e).toString().split('\n').slice(0, 3).join(' | ')); } };
(async () => {
  const day = new Date().toISOString().slice(0, 10);
  await turn('better-sqlite3', async () => {
    const Database = require('better-sqlite3'), db = new Database('data/trades.db'); db.pragma('journal_mode = WAL');
    db.exec("CREATE TABLE IF NOT EXISTS trades (id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, qty REAL, open INTEGER DEFAULT 1, at DATETIME DEFAULT CURRENT_TIMESTAMP)");
    const r = db.prepare('INSERT INTO trades (symbol, qty) VALUES (@symbol, @qty)').run({ symbol: 'BTC', qty: 1.5, more: 1 }); is([r.changes, r.lastInsertRowid], [1, 1], 'insert by name');
    const g = db.prepare('SELECT * FROM trades WHERE symbol = ? AND open = 1').get('BTC'); is([g.qty, g.at.slice(0, 10)], [1.5, day], 'get, the time of the default'); is(db.prepare('SELECT * FROM trades WHERE symbol = ?').get('ETH'), undefined, 'no row');
    is(db.prepare('SELECT count(*) FROM trades').pluck().get(), 1, 'pluck'); const many = db.transaction(l => { for (const x of l) db.prepare('INSERT INTO trades (symbol, qty) VALUES (?, ?)').run(x, 2); }); many(['A', 'B']); is(new Database('data/trades.db').prepare('SELECT symbol FROM trades').all().map(x => x.symbol), ['BTC', 'A', 'B'], 'opened again');
    let bad = ''; try { db.prepare('SELECT * FROM nothing').all(); } catch (e) { bad = e.name; } is(bad, 'SqliteError', 'a table nobody made'); bad = ''; try { db.exec("ATTACH DATABASE 'x.db' AS y"); } catch (e) { bad = e.code; } is(bad, 'SQLITE_AUTH', 'no other file');
    is(db.prepare("SELECT date('now') d, datetime('now', '-1 day') y").get().d, day, 'now');
  });
  await turn('sqlite3', async () => {
    const sqlite3 = require('sqlite3').verbose(); const db = new sqlite3.Database(':memory:');
    const r = await new Promise((done, fail) => db.serialize(() => { db.run('CREATE TABLE p (id INTEGER PRIMARY KEY, s TEXT)'); db.run('INSERT INTO p (s) VALUES (?)', ['x'], function (e) { if (e) return fail(e); const id = this.lastID; db.all('SELECT * FROM p', (e, rows) => db.get('SELECT * FROM p WHERE s = ?', 'y', (e, row) => done([id, rows, row === undefined]))); }); }));
    is(r, [1, [{ id: 1, s: 'x' }], true], 'callbacks');
    const { open } = require('sqlite'), d = await open({ filename: './b.db', driver: sqlite3.Database }); await d.exec('CREATE TABLE q (a)'); is([(await d.run('INSERT INTO q VALUES (?)', 5)).changes, await d.get('SELECT * FROM q')], [1, { a: 5 }], 'promises');
  });
  await turn('pg', async () => {
    const { Pool } = require('pg'), pool = new Pool({ connectionString: process.env.DATABASE_URL }), c = await pool.connect();
    await c.query(`CREATE TABLE IF NOT EXISTS positions (id SERIAL PRIMARY KEY, symbol VARCHAR(20) NOT NULL UNIQUE, qty NUMERIC(20,8), open BOOLEAN DEFAULT TRUE, meta JSONB, created_at TIMESTAMPTZ DEFAULT NOW(), ref UUID DEFAULT gen_random_uuid()); CREATE INDEX IF NOT EXISTS i ON positions USING btree (symbol);`);
    const a = await c.query('INSERT INTO positions (symbol, qty, meta) VALUES ($1, $2, $3::jsonb) RETURNING *', ['BTC', 0.5, { a: 1 }]); const r = a.rows[0]; is([a.rowCount, r.id, r.qty, r.open, r.meta, r.created_at instanceof Date, r.ref.length], [1, 1, '0.5', true, { a: 1 }, true, 36], 'returning, kinds');
    await c.query('INSERT INTO positions (symbol, qty) VALUES ($1, $2) ON CONFLICT (symbol) DO UPDATE SET qty = EXCLUDED.qty', ['BTC', 2]); is((await pool.query("SELECT COUNT(*) FROM positions WHERE symbol = ANY($1) AND created_at > NOW() - INTERVAL '24 hours'", [['BTC', 'ETH']])).rows[0].count, '1', 'any, interval, count');
    is((await pool.query('SELECT qty FROM positions WHERE symbol ILIKE $1 FOR UPDATE', ['btc'])).rows, [{ qty: '2' }], 'like without case'); is((await pool.query('SELECT * FROM orders WHERE status = $1 ORDER BY created_at DESC LIMIT 1', ['open'])).rows, [], 'a table made elsewhere');
    await pool.query('INSERT INTO orders (symbol, status) VALUES ($1, $2)', ['BTC', 'open']); is((await pool.query('SELECT o.symbol, o.status FROM orders o WHERE o.status = $1', ['open'])).rows, [{ symbol: 'BTC', status: 'open' }], 'and written');
    is((await pool.query('SELECT u.name, api_keys.secret FROM api_keys JOIN people u ON api_keys.person_id = u.id WHERE api_keys.active = true')).rows, [], 'two tables made elsewhere, joined');
    let bad = ''; try { await pool.query('INSERT INTO positions (symbol) VALUES ($1)', ['BTC']); } catch (e) { bad = e.code; } is(bad, '23505', 'twice the same'); await c.query('BEGIN'); await c.query('COMMIT'); c.release();
    const postgres = require('postgres'), sql = postgres('x'); await sql`insert into t2 ${sql({ a: 1, b: 'z' })}`; is([...await sql`select a, b from t2 where b = ${'z'}`], [{ a: 1, b: 'z' }], 'tagged');
    const db = require('pg-promise')()('x'); is([await db.one('INSERT INTO t3(a) VALUES(${a}) RETURNING a', { a: 7 }), await db.oneOrNone('SELECT * FROM t3 WHERE a = $1', 8)], [{ a: 7 }, null], 'pg-promise');
  });
  await turn('mysql', async () => {
    const mysql = require('mysql2/promise'), c = await mysql.createConnection({}); await c.execute("CREATE TABLE IF NOT EXISTS `trade` (`id` INT NOT NULL AUTO_INCREMENT, `side` ENUM('BUY','SELL') NOT NULL, `px` DECIMAL(10,2), `at` DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP, PRIMARY KEY (`id`), KEY `s` (`side`)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4");
    const [r] = await c.query('INSERT INTO trade (side, px) VALUES ?', [[['BUY', 1], ['SELL', 2]]]); const [rows] = await c.execute('SELECT side, px FROM trade WHERE at > DATE_SUB(NOW(), INTERVAL 1 DAY) AND side IN (?)', ['SELL']); is([r.affectedRows, r.insertId, rows], [2, 2, [{ side: 'SELL', px: 2 }]], 'rows at once');
    await c.query('INSERT INTO trade (id, side, px) VALUES (1, "BUY", 9) ON DUPLICATE KEY UPDATE px = VALUES(px)'.replace(/"/g, "'")); const old = require('mysql').createPool({}); is(await new Promise(done => old.query('SELECT px FROM trade WHERE ?? = ?', ['id', 1], (e, x) => done(e || x))), [{ px: 9 }], 'the same key, callbacks');
  });
  await turn('redis', async () => {
    const Redis = require('ioredis'), r = new Redis('redis://x'); await r.set('k', JSON.stringify({ a: 1 }), 'EX', 60); is([await r.get('k'), await r.ttl('k'), await r.get('none'), await r.set('k', 1, 'NX')], ['{"a":1}', 60, null, null], 'strings'); await r.hset('h', { a: 1, b: 2 }); await r.hset('h', 'c', 3); is([await r.hgetall('h'), await r.hget('h', 'z')], [{ a: '1', b: '2', c: '3' }, null], 'hashes');
    await r.zadd('z', 5, 'five', 1, 'one'); is([await r.zrange('z', 0, -1, 'WITHSCORES'), await r.zrangebyscore('z', '(1', '+inf')], [['one', '1', 'five', '5'], ['five']], 'sorted sets'); is(await r.pipeline().incr('n').incr('n').exec(), [[null, 1], [null, 2]], 'a pipeline');
    const { createClient } = require('redis'), c = createClient({ url: 'x' }); c.on('error', () => {}); await c.connect(); await c.set('v', 'x', { EX: 1 }); const before = await c.get('v'); await new Promise(f => setTimeout(f, 61000)); is([before, await c.get('v'), await c.hGetAll('h')], ['x', null, { a: '1', b: '2', c: '3' }], 'ends with its time');
    const heard = new Promise(done => { const s = c.duplicate(); s.connect().then(() => s.subscribe('ch', (m, ch) => done([m, ch]))); }); await new Promise(f => setTimeout(f, 10)); await r.publish('ch', 'hello'); is(await heard, ['hello', 'ch'], 'a channel');
  });
  await turn('mongodb', async () => {
    const { MongoClient, ObjectId } = require('mongodb'), client = new MongoClient('mongodb://x'); await client.connect(); const c = client.db('bot').collection('trades'); const { insertedId } = await c.insertOne({ s: 'BTC', q: 1, at: new Date() }); await c.insertMany([{ s: 'ETH', q: 3 }, { s: 'BTC', q: 5 }]);
    is([(await c.findOne({ _id: insertedId })).q, (await c.find({ s: 'BTC', q: { $gt: 1 } }).toArray()).length, await c.findOne({ s: 'X' }), await c.countDocuments({ $or: [{ s: 'ETH' }, { q: 5 }] })], [1, 1, null, 2], 'found'); await c.updateOne({ s: 'P' }, { $set: { open: true }, $inc: { n: 2 } }, { upsert: true }); is([(await c.findOne({ s: 'P' })).n, (await c.find().sort({ q: -1 }).limit(1).toArray())[0].q], [2, 5], 'written anew, sorted');
    is(await c.aggregate([{ $match: { s: 'BTC' } }, { $group: { _id: '$s', sum: { $sum: '$q' }, n: { $sum: 1 } } }]).toArray(), [{ _id: 'BTC', sum: 6, n: 2 }], 'grouped');
  });
  await turn('supabase', async () => {
    const { createClient } = require('@supabase/supabase-js'), s = createClient('x', 'y'); is((await s.from('positions').select('*').eq('status', 'open').maybeSingle()), { data: null, error: null, count: null, status: 200, statusText: 'OK' }, 'nothing yet'); const a = await s.from('positions').insert({ symbol: 'BTC', status: 'open' }).select().single(); is([a.data.id, a.data.symbol, a.error], [1, 'BTC', null], 'inserted');
    await s.from('positions').update({ status: 'closed' }).eq('id', 1); is([(await s.from('positions').select('id', { count: 'exact', head: true }).eq('status', 'closed')).count, (await s.from('positions').select().eq('status', 'open').single()).error.code], [1, 'PGRST116'], 'changed');
  });
  await turn('prisma', async () => {
    const { PrismaClient, Prisma, Side } = require('@prisma/client'), p = new PrismaClient(); is(await p.trade.findFirst({ where: { status: 'OPEN' } }), null, 'no trade'); const b = await p.bot.create({ data: { name: 'one', trades: { create: [{ side: Side.LONG, price: 5 }] } } }); const t = await p.trade.findFirst({ where: { status: 'OPEN', price: { gt: 1 } }, include: { bot: true }, orderBy: { createdAt: 'desc' } });
    is([t.side, t.status, Number(t.price), t.bot.name, t.botId === b.id, t.createdAt instanceof Date], ['LONG', 'OPEN', 5, 'one', true, true], 'defaults and relations'); await p.trade.update({ where: { id: t.id }, data: { status: 'CLOSED', price: { increment: 2 } } }); const s = await p.trade.aggregate({ _sum: { price: true }, _count: true }); is([Number(s._sum.price), s._count, (await p.trade.findMany({ where: { NOT: { status: 'CLOSED' } } })).length], [7, 1, 0], 'summed');
    let bad = ''; try { await p.bot.create({ data: { name: 'one' } }); } catch (e) { bad = [e.code, e instanceof Prisma.PrismaClientKnownRequestError].join(); } is(bad, 'P2002,true', 'twice the same'); is(await p.$transaction(async q => q.bot.count()), 1, 'a transaction');
  });
  await turn('drizzle', async () => {
    const { pgTable, serial, text, numeric, timestamp, boolean, uniqueIndex } = require('drizzle-orm/pg-core'), { eq, and, desc, gt, sql, count, sum, relations, isNull } = require('drizzle-orm'), { drizzle } = require('drizzle-orm/node-postgres');
    const bots = pgTable('bots', { id: serial('id').primaryKey(), name: text('name').notNull().unique() }), trades = pgTable('trades', { id: serial('id').primaryKey(), botId: serial('bot_id').references(() => bots.id), side: text('side'), price: numeric('price', { precision: 10, scale: 2 }), open: boolean('is_open').default(true), at: timestamp('at').defaultNow() });
    const botsRel = relations(bots, ({ many }) => ({ trades: many(trades) })), tradesRel = relations(trades, ({ one }) => ({ bot: one(bots, { fields: [trades.botId], references: [bots.id] }) })); const db = drizzle({}, { schema: { bots, trades, botsRel, tradesRel } });
    const loose = pgTable('loose_ends', { id: text('id').primaryKey().default(sql`gen_random_uuid()`), tags: text('tags').default(sql`'{}'::text[]`) }); is([(await db.insert(loose).values({}).returning())[0].id.length, (await db.query.looseEnds.findFirst()).tags], [36, []], 'a default in SQL, a table by its name');
    is(await db.select().from(trades).where(eq(trades.open, true)), [], 'no trade'); const [b] = await db.insert(bots).values({ name: 'one' }).returning(); const [t] = await db.insert(trades).values([{ botId: b.id, side: 'buy', price: 5 }, { botId: b.id, side: 'sell', price: '12.5' }]).returning({ id: trades.id }); is([b.id, t], [1, { id: 1 }], 'returned');
    is((await db.select({ side: trades.side, bot: bots.name }).from(trades).innerJoin(bots, eq(trades.botId, bots.id)).where(and(eq(trades.open, true), gt(trades.price, 6))).orderBy(desc(trades.at)).limit(1)), [{ side: 'sell', bot: 'one' }], 'joined'); await db.update(trades).set({ open: false, price: sql`${trades.price} + 1` }).where(eq(trades.id, 1)); is((await db.query.trades.findFirst({ where: (x, { eq }) => eq(x.id, 1), with: { bot: true } })).bot.name, 'one', 'with its bot');
    is(await db.select({ open: trades.open, n: count(), s: sum(trades.price), c: sql`count(*)` }).from(trades).groupBy(trades.open).orderBy(desc(trades.open)), [{ open: true, n: 1, s: '12.5', c: 1 }, { open: false, n: 1, s: '6', c: 1 }], 'grouped'); await db.insert(bots).values({ name: 'one' }).onConflictDoUpdate({ target: bots.name, set: { name: 'two' } }); await db.delete(trades).where(eq(trades.side, 'sell')); is([(await db.query.bots.findMany({ with: { trades: true } })).map(x => [x.name, x.trades.length])], [[['two', 1]]], 'changed, deleted');
  });
  await turn('sequelize', async () => {
    const { Sequelize, DataTypes, Op, Model } = require('sequelize'), s = new Sequelize('sqlite::memory:'), Trade = s.define('Trade', { symbol: DataTypes.STRING, qty: { type: DataTypes.FLOAT, defaultValue: 1 }, status: { type: DataTypes.STRING(10), defaultValue: 'open' } }); await s.sync(); const t = await Trade.create({ symbol: 'BTC' }); is([t.qty, t.status, t.id], [1, 'open', 1], 'defaults'); t.status = 'closed'; await t.save();
    is([await Trade.findOne({ where: { status: 'open' } }), (await Trade.findAll({ where: { qty: { [Op.gte]: 1 }, status: { [Op.in]: ['closed'] } }, order: [['id', 'DESC']], limit: 5 })).length, await Trade.count()], [null, 1, 1], 'found'); class P extends Model {} P.init({ a: DataTypes.INTEGER }, { sequelize: s, modelName: 'P' }); is((await P.create({ a: 4 })).a, 4, 'a class');
  });
  await turn('libsql', async () => { const { createClient } = require('@libsql/client'), c = createClient({ url: 'file:x.db' }); await c.execute('CREATE TABLE z (a INTEGER)'); const r = await c.execute({ sql: 'INSERT INTO z VALUES (?)', args: [3] }); is([r.rowsAffected, (await c.execute('SELECT * FROM z')).rows], [1, [{ a: 3 }]], 'libsql'); });
  await turn('bullmq', async () => {
    const { Queue, Worker } = require('bullmq'); let n = 0; const w = new Worker('q', async j => { n += j.data.x; return n; }, { connection: {} }); const q = new Queue('q'); await q.add('a', { x: 2 }); await q.add('b', { x: 3 }, { delay: 60000 }); await q.add('c', { x: 10 }, { repeat: { every: 120000 } }); await new Promise(f => setTimeout(f, 30000)); const one = n; await new Promise(f => setTimeout(f, 240000)); is([one, n], [2, 25], 'jobs, delayed and repeated');
  });
  await turn('firestore', async () => {
    const admin = require('firebase-admin'); admin.initializeApp({ credential: admin.credential.cert({}) }); const db = admin.firestore(); is((await db.collection('b').doc('x').get()).exists, false, 'no document'); await db.collection('b').doc('x').set({ n: 1, at: admin.firestore.FieldValue.serverTimestamp() }); await db.collection('b').doc('x').update({ n: admin.firestore.FieldValue.increment(4) }); const s = await db.collection('b').where('n', '>', 2).get(); is([s.size, s.docs[0].data().n], [1, 5], 'documents');
  });
  console.log(out.join('\n')); console.log(out.filter(x => x[0] === 'F').length, 'faults of', out.length); process.exit(0);
})();
