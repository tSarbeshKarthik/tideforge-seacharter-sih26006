export function planningReducer<T>(state: T, event: { type: string; generation: number; error?: string; payload?: object }): T;
