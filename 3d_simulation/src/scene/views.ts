import type { Point } from '../sim/scenarios.ts'

export const overview: [Point, Point] = [[16, 45, 33], [-1, 1, -2]]
// Named pairs of eye and target, with matching local panoramas. Keep the screenshots
// intact (including dates and attribution) and fetch only the selected photo.
export const views: { vi: string, en: string, pose?: [Point, Point], photo?: string }[] = [
  { vi: 'Toàn cảnh', en: 'Overview', pose: overview },
  { vi: 'Góc cửa hàng', en: 'Photo · Corner', pose: [[-5.04, 1.58, -18.32], [-5.64, .88, -15.63]] },
  { vi: 'Vạch qua đường', en: 'Photo · Wide', pose: [[5.12, 1.64, -13.91], [-6.7, 2.26, -15.99]] },
  { vi: 'Sát vỉa hè', en: 'Photo · Curb', pose: [[-5.71, 1.04, -13.81], [-4.32, .59, -17.88]] },
  { vi: 'Gateway → Server', en: 'Gateway → Server', pose: [[-11.48, 1.51, -16.34], [-11.9, 1.05, -17.33]] },
  { vi: 'X-quang', en: 'Node X-Ray' },
  { vi: 'Ao Sen ↔ Đại An', en: 'Ao Sen ↔ Dai An', pose: [[0, 72, 8], [0, 0, 0]] },
  { vi: 'Cận cảnh cột', en: 'Node close-up' },
  {
    vi: 'Hướng Co.opmart', en: 'Facing Co.opmart', pose: [[-8.44, 2.71, -7.69], [26, 2.88, -5.7]],
    photo: new URL('../../location/Screenshot from 2026-12-19 03-55-04.png', import.meta.url).href
  },
  {
    vi: 'Dọc Trần Phú', en: 'Tran Phu corridor', pose: [[1.5, 2.82, -7.03], [-33, 3.17, -8.55]],
    photo: new URL('../../location/Screenshot from 2026-12-19 03-55-20.png', import.meta.url).href
  },
  {
    vi: 'Nguyễn Văn Lộc', en: 'Nguyen Van Loc', pose: [[.45, 2.69, -13.27], [.18, 3.94, -40]],
    photo: new URL('../../location/Screenshot from 2026-12-19 03-56-11.png', import.meta.url).href
  },
  {
    vi: 'Cây xăng Đại An', en: 'Dai An petrol station', pose: [[-5.42, 2.91, 8.96], [-32, 3.77, 9.1]],
    photo: new URL('../../location/Screenshot from 2026-12-19 03-56-45.png', import.meta.url).href
  },
  {
    vi: 'Từ ĐH Kiến trúc', en: 'From the university', pose: [[.05, 2.75, 14.73], [.11, 6.11, -17]],
    photo: new URL('../../location/Screenshot from 2026-12-19 03-57-05.png', import.meta.url).href
  },
  {
    vi: 'Cầu đi bộ', en: 'Footbridge', pose: [[39, 2.84, -3.54], [44.51, 3.94, -14.29]],
    photo: new URL('../../location/Screenshot from 2026-12-19 03-53-53.png', import.meta.url).href
  }
]
