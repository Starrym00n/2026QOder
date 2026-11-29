/** 类别量化规则；类别 ID 与后端 GadaSeg 十类契约一致。 */

export type ClassRuleKind = 'crack' | 'areal' | 'structural' | 'other'

export type MetricKind =
  | 'length'
  | 'maxWidth'
  | 'meanWidth'
  | 'area'
  | 'areaRatio'
  | 'visibleLength'

export interface ClassRule {
  readonly kind: ClassRuleKind
  readonly label: string
  readonly metrics: readonly MetricKind[]
  readonly reason: string | null
}

export const CRACK_CLASS_ID = 0
export const EXPOSED_BAR_CLASS_ID = 1
export const MARK_CLASS_ID = 3

const CRACK_RULE: ClassRule = {
  kind: 'crack',
  label: '裂缝',
  metrics: ['length', 'maxWidth', 'meanWidth'],
  reason: null,
}

const AREAL_RULE: ClassRule = {
  kind: 'areal',
  label: '面状',
  metrics: ['area', 'areaRatio'],
  reason: null,
}

const EXPOSED_BAR_RULE: ClassRule = {
  kind: 'areal',
  label: '面状',
  metrics: ['area', 'areaRatio', 'visibleLength'],
  reason: null,
}

const STRUCTURAL_RULE: ClassRule = {
  kind: 'structural',
  label: '构件',
  metrics: [],
  reason: '构件类（管道、钢接缝、接缝）用于定位构件或连接部位，不表示病害面积或宽度，本面板不做病害量化。',
}

const MARK_RULE: ClassRule = {
  kind: 'other',
  label: '待确认',
  metrics: [],
  reason: 'mark 的类别含义尚未确认，暂归入其他/待确认，不参与病害量化。',
}

const UNKNOWN_RULE: ClassRule = {
  kind: 'other',
  label: '未知',
  metrics: [],
  reason: '未知类别，暂不参与量化。',
}

/** 十类模型的量化规则表；未列出的类别一律按“其他/待确认”处理。 */
export const CLASS_RULES: Readonly<Record<number, ClassRule>> = {
  0: CRACK_RULE,
  1: EXPOSED_BAR_RULE,
  2: AREAL_RULE,
  3: MARK_RULE,
  4: STRUCTURAL_RULE,
  5: AREAL_RULE,
  6: STRUCTURAL_RULE,
  7: AREAL_RULE,
  8: STRUCTURAL_RULE,
  9: AREAL_RULE,
}

export const STRUCTURAL_CLASS_IDS: readonly number[] = [4, 6, 8]

export function classRuleFor(classId: number): ClassRule {
  return CLASS_RULES[classId] ?? UNKNOWN_RULE
}
