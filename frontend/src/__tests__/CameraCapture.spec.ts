import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import CameraCapture from '@/components/CameraCapture.vue'
import PhotoPicker from '@/components/PhotoPicker.vue'

function fakeStream() {
  const listeners: Record<string, () => void> = {}
  const track = {
    stop: vi.fn(),
    addEventListener: (type: string, fn: () => void) => (listeners[type] = fn),
    end: () => listeners.ended?.(),
  }
  return {
    track,
    stream: { getTracks: () => [track], getVideoTracks: () => [track] } as unknown as MediaStream,
  }
}

function setMediaDevices(getUserMedia: unknown) {
  Object.defineProperty(navigator, 'mediaDevices', {
    configurable: true,
    value: getUserMedia === undefined ? undefined : { getUserMedia },
  })
}

function setSecure(value: boolean) {
  Object.defineProperty(window, 'isSecureContext', { configurable: true, value })
}

beforeEach(() => {
  vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue()
  Object.defineProperty(HTMLVideoElement.prototype, 'videoWidth', {
    configurable: true,
    get: () => 1600,
  })
  Object.defineProperty(HTMLVideoElement.prototype, 'videoHeight', {
    configurable: true,
    get: () => 1200,
  })
  setSecure(true)
})

afterEach(() => {
  vi.restoreAllMocks()
  document.body.innerHTML = ''
})

describe('CameraCapture', () => {
  it('opens the rear camera and stops it when closed', async () => {
    const { track, stream } = fakeStream()
    const getUserMedia = vi.fn().mockResolvedValue(stream)
    setMediaDevices(getUserMedia)
    const wrapper = mount(CameraCapture, { attachTo: document.body })
    await flushPromises()

    const constraints = getUserMedia.mock.calls[0]![0] as MediaStreamConstraints
    expect(constraints.audio).toBe(false)
    expect((constraints.video as MediaTrackConstraints).facingMode).toEqual({
      ideal: 'environment',
    })
    expect((constraints.video as MediaTrackConstraints).aspectRatio).toEqual({ ideal: 4 / 3 })
    expect(document.body.querySelector('.guide')).not.toBeNull()
    expect(document.body.querySelector<HTMLButtonElement>('.shutter')!.disabled).toBe(false)

    wrapper.unmount()
    expect(track.stop).toHaveBeenCalled()
  })

  it('stops a stream that arrives after the dialog was closed', async () => {
    const { track, stream } = fakeStream()
    let resolve!: (s: MediaStream) => void
    setMediaDevices(vi.fn(() => new Promise<MediaStream>((r) => (resolve = r))))
    const wrapper = mount(CameraCapture, { attachTo: document.body })
    wrapper.unmount()
    resolve(stream)
    await flushPromises()
    expect(track.stop).toHaveBeenCalled()
  })

  it('shows a message and offers the system camera when permission is denied', async () => {
    setMediaDevices(vi.fn().mockRejectedValue(new DOMException('no', 'NotAllowedError')))
    const wrapper = mount(CameraCapture, { attachTo: document.body })
    await flushPromises()

    expect(document.body.textContent).toContain('沒有相機權限')
    expect(document.body.querySelector<HTMLButtonElement>('.shutter')!.disabled).toBe(true)
    const fallback = [...document.body.querySelectorAll('button')].find((b) =>
      b.textContent?.includes('改用系統相機'),
    )!
    fallback.click()
    expect(wrapper.emitted('fallback')).toHaveLength(1)
    wrapper.unmount()
  })

  it('captures the full video frame as a JPEG file', async () => {
    const { track, stream } = fakeStream()
    setMediaDevices(vi.fn().mockResolvedValue(stream))
    const drawImage = vi.fn()
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
      drawImage,
    } as unknown as CanvasRenderingContext2D)
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation(function (
      this: HTMLCanvasElement,
      callback: BlobCallback,
      type?: string,
    ) {
      expect([this.width, this.height]).toEqual([1600, 1200])
      callback(new Blob(['jpg'], { type }))
    })
    const wrapper = mount(CameraCapture, { attachTo: document.body })
    await flushPromises()

    document.body.querySelector<HTMLButtonElement>('.shutter')!.click()
    await flushPromises()

    expect(drawImage).toHaveBeenCalledWith(expect.any(HTMLVideoElement), 0, 0, 1600, 1200)
    const file = wrapper.emitted('capture')![0]![0] as File
    expect(file.type).toBe('image/jpeg')
    expect(file.name).toBe('camera.jpg')
    expect(track.stop).toHaveBeenCalled()
    wrapper.unmount()
  })

  it('shows an error when the camera stops mid-preview', async () => {
    const { track, stream } = fakeStream()
    setMediaDevices(vi.fn().mockResolvedValue(stream))
    const wrapper = mount(CameraCapture, { attachTo: document.body })
    await flushPromises()
    track.end()
    await flushPromises()
    expect(document.body.textContent).toContain('相機中斷了')
    expect(document.body.querySelector<HTMLButtonElement>('.shutter')!.disabled).toBe(true)
    expect(track.stop).toHaveBeenCalled()
    wrapper.unmount()
  })

  it('closes on Escape', async () => {
    setMediaDevices(vi.fn().mockResolvedValue(fakeStream().stream))
    const wrapper = mount(CameraCapture, { attachTo: document.body })
    await flushPromises()
    document.body
      .querySelector('.camera')!
      .dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    expect(wrapper.emitted('cancel')).toHaveLength(1)
    wrapper.unmount()
  })
})

describe('PhotoPicker camera button', () => {
  function cameraButton(wrapper: ReturnType<typeof mount>) {
    return wrapper.findAll('button').find((b) => b.text() === '拍照')!
  }

  it('opens the live camera when it is available', async () => {
    setMediaDevices(vi.fn().mockResolvedValue(fakeStream().stream))
    const wrapper = mount(PhotoPicker, { props: { hasPhoto: false }, attachTo: document.body })
    await cameraButton(wrapper).trigger('click')
    await flushPromises()
    expect(wrapper.findComponent(CameraCapture).exists()).toBe(true)
    wrapper.unmount()
  })

  it('falls back to the system camera input without HTTPS', async () => {
    setSecure(false)
    setMediaDevices(vi.fn())
    const click = vi.spyOn(HTMLInputElement.prototype, 'click').mockImplementation(() => {})
    const wrapper = mount(PhotoPicker, { props: { hasPhoto: false }, attachTo: document.body })
    await cameraButton(wrapper).trigger('click')
    expect(wrapper.findComponent(CameraCapture).exists()).toBe(false)
    expect(click).toHaveBeenCalledTimes(1)
    expect((click.mock.contexts[0] as HTMLInputElement).getAttribute('capture')).toBe('environment')
    wrapper.unmount()
  })

  it('falls back when getUserMedia is missing', async () => {
    setMediaDevices(undefined)
    const click = vi.spyOn(HTMLInputElement.prototype, 'click').mockImplementation(() => {})
    const wrapper = mount(PhotoPicker, { props: { hasPhoto: false }, attachTo: document.body })
    await cameraButton(wrapper).trigger('click')
    expect(click).toHaveBeenCalledTimes(1)
    wrapper.unmount()
  })

  it('passes a captured photo on and closes the camera', async () => {
    setMediaDevices(vi.fn().mockResolvedValue(fakeStream().stream))
    const wrapper = mount(PhotoPicker, { props: { hasPhoto: false }, attachTo: document.body })
    await cameraButton(wrapper).trigger('click')
    await flushPromises()
    const file = new File(['x'], 'camera.jpg', { type: 'image/jpeg' })
    wrapper.findComponent(CameraCapture).vm.$emit('capture', file)
    await flushPromises()
    expect(wrapper.emitted('select')![0]).toEqual([file])
    expect(wrapper.findComponent(CameraCapture).exists()).toBe(false)
    wrapper.unmount()
  })
})
