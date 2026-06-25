"use client";

import { useCallback, useEffect, useId, useState } from "react";
import { listUniversities, type University } from "@/lib/universities-api";

type Props = {
  value: string | null;
  onChange: (university: University | null) => void;
  disabled?: boolean;
  label?: string;
};

export function UniversityCombobox({
  value,
  onChange,
  disabled = false,
  label = "University or college",
}: Props) {
  const listId = useId();
  const [query, setQuery] = useState("");
  const [options, setOptions] = useState<University[]>([]);
  const [selected, setSelected] = useState<University | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!value) {
      setSelected(null);
      return;
    }
    if (selected?.id === value) return;
    let cancelled = false;
    void listUniversities({ q: query || undefined, limit: 50 }).then((res) => {
      if (cancelled) return;
      const match = res.items.find((item) => item.id === value) ?? null;
      setSelected(match);
      if (match) setQuery(match.name);
    });
    return () => {
      cancelled = true;
    };
  }, [value, selected?.id, query]);

  const search = useCallback(async (term: string) => {
    setLoading(true);
    try {
      const res = await listUniversities({ q: term || undefined, limit: 20 });
      setOptions(res.items);
    } catch {
      setOptions([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const handle = window.setTimeout(() => {
      void search(query);
    }, 250);
    return () => window.clearTimeout(handle);
  }, [query, search]);

  const pick = (uni: University) => {
    setSelected(uni);
    setQuery(uni.name);
    onChange(uni);
  };

  return (
    <div className="space-y-1.5">
      <label htmlFor={listId} className="text-sm font-medium">
        {label}
      </label>
      <input
        id={listId}
        type="text"
        className="w-full rounded-md border px-3 py-2 text-sm"
        placeholder="Search UNZA, CBU, CavendishΓÇª"
        value={query}
        disabled={disabled}
        autoComplete="off"
        list={`${listId}-options`}
        onChange={(event) => {
          setQuery(event.target.value);
          if (selected && event.target.value !== selected.name) {
            setSelected(null);
            onChange(null);
          }
        }}
        onFocus={() => void search(query)}
      />
      <datalist id={`${listId}-options`}>
        {options.map((uni) => (
          <option key={uni.id} value={uni.name} />
        ))}
      </datalist>
      {loading ? (
        <p className="text-xs text-muted-foreground">Searching universitiesΓÇª</p>
      ) : options.length > 0 && !selected ? (
        <ul
          className="max-h-40 overflow-y-auto rounded-md border bg-card text-sm shadow-sm"
          role="listbox"
          aria-label="University suggestions"
        >
          {options.map((uni) => (
            <li key={uni.id}>
              <button
                type="button"
                className="block w-full px-3 py-2 text-left hover:bg-muted/60"
                onClick={() => pick(uni)}
              >
                <span className="font-medium">{uni.name}</span>
                {uni.short_name ? (
                  <span className="text-muted-foreground"> ({uni.short_name})</span>
                ) : null}
                {uni.city ? (
                  <span className="block text-xs text-muted-foreground">{uni.city}</span>
                ) : null}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}