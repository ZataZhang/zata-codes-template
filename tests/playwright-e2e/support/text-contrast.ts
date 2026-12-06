import { expect, type Locator } from '@playwright/test'

/** 使用浏览器合成纯色表面、文字和祖先透明度，再计算实际颜色的对比度。 */
export async function expectReadable(control: Locator, description: string, pseudo: '' | '::placeholder' = '') {
  await expect(control).toBeVisible()
  const contrast = await control.evaluate((element, pseudoElement) => {
    // 左像素模拟实心字，右像素模拟紧邻文字的背景。
    const canvas = document.createElement('canvas')
    canvas.width = 2
    canvas.height = 1
    const pixels = canvas.getContext('2d')!
    const textStyle = getComputedStyle(element, pseudoElement || null)
    pixels.fillStyle = textStyle.color
    pixels.globalAlpha = pseudoElement ? Number(textStyle.opacity) : 1
    pixels.fillRect(0, 0, 1, 1)
    for (let node: Element | null = element; node; node = node.parentElement) {
      const style = getComputedStyle(node)
      pixels.globalCompositeOperation = 'destination-over'
      pixels.globalAlpha = 1
      pixels.fillStyle = style.backgroundColor
      pixels.fillRect(0, 0, 2, 1)
      pixels.globalCompositeOperation = 'destination-in'
      pixels.globalAlpha = Number(style.opacity)
      pixels.fillStyle = 'white'
      pixels.fillRect(0, 0, 2, 1)
    }
    pixels.globalCompositeOperation = 'destination-over'
    pixels.globalAlpha = 1
    pixels.fillStyle = 'white'
    pixels.fillRect(0, 0, 2, 1)
    const rgba = pixels.getImageData(0, 0, 2, 1).data
    function luminance(offset: number) {
      const [red, green, blue] = Array.from(rgba.slice(offset, offset + 3), channel => {
        const value = channel / 255
        return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4
      })
      return 0.2126 * red + 0.7152 * green + 0.0722 * blue
    }
    const foreground = luminance(0)
    const background = luminance(4)
    return (Math.max(foreground, background) + 0.05) / (Math.min(foreground, background) + 0.05)
  }, pseudo)
  expect(contrast, description).toBeGreaterThanOrEqual(4.5)
}
