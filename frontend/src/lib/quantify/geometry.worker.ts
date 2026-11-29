import { computeQuantify, type QuantifyRequest, type QuantifyResult } from './pipeline'

interface RequestMessage {
  readonly id: number
  readonly request: QuantifyRequest
}

type ResponseMessage =
  | { readonly id: number; readonly ok: true; readonly result: QuantifyResult }
  | { readonly id: number; readonly ok: false; readonly error: string }

const scope = self as unknown as {
  onmessage: ((event: MessageEvent<RequestMessage>) => void) | null
  postMessage: (message: ResponseMessage) => void
}

scope.onmessage = async (event: MessageEvent<RequestMessage>) => {
  const { id, request } = event.data
  try {
    const result = await computeQuantify(request)
    scope.postMessage({ id, ok: true, result })
  } catch (cause) {
    scope.postMessage({
      id,
      ok: false,
      error: cause instanceof Error ? cause.message : '像素几何计算失败',
    })
  }
}
