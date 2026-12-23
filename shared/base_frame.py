"""Khung chuẩn (base frame) chung cho mọi tool điều khiển game: ảnh chụp (Steam, giả lập) được thu về BASE_W x BASE_H
trước khi nhận diện, và mọi tọa độ trong tool tính trên khung này. Khung rộng hơn 16:9 (điện thoại, giả lập 20:9) giữ
chiều cao BASE_H, chiều ngang nới ra theo tỉ lệ.

Chỉ đổi số ở đây (bản Android: ShopLayout.PC_W / PC_H); không viết lại 960 / 540 ở nơi khác. 960x540 chia đúng cho các
cỡ hay gặp: 1280x720 (x3/4), 1440x810 (x2/3), 1920x1080 (x1/2), điện thoại 2400x1080 -> 1200x540.
"""
BASE_W, BASE_H = 960, 540
MAX_CONTENT_W = 1184
