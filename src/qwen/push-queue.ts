// PushQueue - async iterable queue for multi-turn conversations

export class PushQueue<T> {
  private queue: T[] = [];
  private resolve: ((value: IteratorResult<T>) => void) | null = null;
  private isClosed = false;

  push(item: T): void {
    if (this.isClosed) return;
    if (this.resolve) {
      this.resolve({ value: item, done: false });
      this.resolve = null;
    } else {
      this.queue.push(item);
    }
  }

  close(): void {
    this.isClosed = true;
    if (this.resolve) {
      this.resolve({ value: undefined as unknown as T, done: true });
      this.resolve = null;
    }
  }

  [Symbol.asyncIterator](): AsyncIterator<T> {
    return {
      next: (): Promise<IteratorResult<T>> => {
        if (this.queue.length > 0) {
          return Promise.resolve({ value: this.queue.shift()!, done: false });
        }
        if (this.isClosed) {
          return Promise.resolve({ value: undefined as unknown as T, done: true });
        }
        return new Promise((resolve) => {
          this.resolve = resolve;
        });
      },
    };
  }
}
