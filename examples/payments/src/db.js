import pg from 'pg';

pg.types.setTypeParser(20, Number); // bigint: our amounts are far below 2^53
export const pool = new pg.Pool({ connectionString: process.env.DATABASE_URL });

export async function transaction(work) {
  const db = await pool.connect();
  try {
    await db.query('BEGIN');
    const result = await work(db);
    await db.query('COMMIT');
    return result;
  } catch (e) {
    await db.query('ROLLBACK');
    throw e;
  } finally {
    db.release();
  }
}
