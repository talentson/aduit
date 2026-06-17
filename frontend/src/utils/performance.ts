export function trackApiRequest(url: string, method: string, duration: number, status: number) {
  if (typeof performance !== 'undefined' && performance.mark) {
    performance.mark(`api-${method}-${url}-${Date.now()}`)
  }
}