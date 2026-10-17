export function trackApiRequest(url: string, method: string, _duration: number, _status: number) {
  if (typeof performance !== 'undefined' && performance.mark) {
    performance.mark(`api-${method}-${url}-${Date.now()}`)
  }
}