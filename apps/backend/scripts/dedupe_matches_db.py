import asyncio
from app.core.deps import get_supabase

async def main():
    print("Fetching matches...")
    supabase = get_supabase()
    res = supabase.table('matches').select('id, user_id, job_id, created_at, jobs(title, company)').in_('status', ['new', 'viewed', 'saved', 'applied']).execute()
    matches = res.data
    print(f"Found {len(matches)} active matches.")
    
    seen = {}
    to_delete = []
    
    for m in matches:
        user_id = m.get('user_id')
        job = m.get('jobs') or {}
        title = str(job.get('title') or '').strip().lower()
        company = str(job.get('company') or '').strip().lower()
        
        if not title and not company:
            continue
            
        key = f"{user_id}::{title}::{company}"
        
        if key not in seen:
            seen[key] = m
        else:
            existing = seen[key]
            if m['created_at'] > existing['created_at']:
                to_delete.append(existing['id'])
                seen[key] = m
            else:
                to_delete.append(m['id'])
                
    print(f"Found {len(to_delete)} duplicate matches to delete.")
    
    if not to_delete:
        print("Nothing to do!")
        return

    # Delete in batches
    batch_size = 100
    for i in range(0, len(to_delete), batch_size):
        batch = to_delete[i:i+batch_size]
        print(f"Deleting batch {i//batch_size + 1} ({len(batch)} matches)...")
        supabase.table('matches').delete().in_('id', batch).execute()

    print("Done! Duplicate matches deleted.")

if __name__ == "__main__":
    asyncio.run(main())
