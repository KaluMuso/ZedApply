import asyncio
from app.core.deps import get_supabase

async def main():
    print("Fetching active jobs...")
    supabase = get_supabase()
    res = supabase.table('jobs').select('id, title, company, location, created_at').eq('is_active', True).execute()
    jobs = res.data
    print(f"Found {len(jobs)} active jobs.")

    seen = {}
    duplicates = []

    for j in jobs:
        # Key on title + company + location (handling None)
        title = str(j.get('title') or '').strip().lower()
        company = str(j.get('company') or '').strip().lower()
        
        # We only deduplicate if both title and company exist to be safe
        if not title or not company:
            continue
            
        key = f"{title}|{company}"
        
        if key not in seen:
            seen[key] = j
        else:
            existing = seen[key]
            # Keep the newest one
            if j['created_at'] > existing['created_at']:
                duplicates.append(existing['id'])
                seen[key] = j
            else:
                duplicates.append(j['id'])

    print(f"Found {len(duplicates)} duplicate jobs to deactivate.")
    
    if not duplicates:
        print("Nothing to do!")
        return

    # Deactivate in batches
    batch_size = 100
    for i in range(0, len(duplicates), batch_size):
        batch = duplicates[i:i+batch_size]
        print(f"Deactivating batch {i//batch_size + 1} ({len(batch)} jobs)...")
        supabase.table('jobs').update({'is_active': False}).in_('id', batch).execute()

    print("Done! Duplicate jobs deactivated.")

if __name__ == "__main__":
    asyncio.run(main())
