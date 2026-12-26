(()=>{"use strict"; const modules={};
modules.schemaUtils=(()=>{const module={};
'use strict';

function isPlainObject(value) {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) return false;
  const proto = Object.getPrototypeOf(value);
  return proto === Object.prototype || proto === null;
}

function deepClone(value, seen = new Map()) {
  if (!value || typeof value !== 'object') return value;
  if (seen.has(value)) return seen.get(value);
  const copy = Array.isArray(value) ? [] : {};
  seen.set(value, copy);
  for (const [key, child] of Object.entries(value)) copy[key] = deepClone(child, seen);
  return copy;
}

function stableStringify(value) {
  const seen = new WeakSet();
  const render = (input) => {
    if (input === null || typeof input !== 'object') return JSON.stringify(input);
    if (seen.has(input)) return '"[Circular]"';
    seen.add(input);
    if (Array.isArray(input)) return `[${input.map(render).join(',')}]`;
    const out = `{${Object.keys(input).sort().map((key) => `${JSON.stringify(key)}:${render(input[key])}`).join(',')}}`;
    seen.delete(input);
    return out;
  };
  return render(value);
}

function deepEqual(left, right) {
  return stableStringify(left) === stableStringify(right);
}

function escapePointerSegment(segment) {
  return String(segment).replace(/~/g, '~0').replace(/\//g, '~1');
}

function unescapePointerSegment(segment) {
  return String(segment).replace(/~1/g, '/').replace(/~0/g, '~');
}

function joinPointer(base, segment) {
  return `${base || '#'}/${escapePointerSegment(segment)}`;
}

function dataPath(path, segment) {
  if (typeof segment === 'number') return `${path}[${segment}]`;
  if (/^[A-Za-z_$][A-Za-z0-9_$]*$/.test(String(segment))) return `${path}.${segment}`;
  return `${path}[${JSON.stringify(String(segment))}]`;
}

function resolveLocalRef(root, ref) {
  if (typeof ref !== 'string' || ref.length === 0) {
    return { error: 'malformed-ref', message: '$ref must be a non-empty string' };
  }
  if (!ref.startsWith('#')) {
    return { error: 'external-ref-unsupported', message: `External reference ${ref} is not resolved because this tool never performs network or file resolution` };
  }
  if (ref === '#') return { value: root, pointer: '#' };
  if (!ref.startsWith('#/')) {
    return { error: 'unsupported-ref', message: `Only JSON Pointer fragment references are supported; got ${ref}` };
  }
  let current = root;
  const parts = ref.slice(2).split('/').map(unescapePointerSegment);
  for (const part of parts) {
    if (!current || typeof current !== 'object' || !(part in current)) {
      return { error: 'unresolved-ref', message: `Reference ${ref} does not exist`, pointer: `#/${parts.map(escapePointerSegment).join('/')}` };
    }
    current = current[part];
  }
  return { value: current, pointer: `#/${parts.map(escapePointerSegment).join('/')}` };
}

function dereference(schema, root, options = {}) {
  const maxDepth = options.maxDepth ?? 50;
  const chain = [];
  let current = schema;
  let pointer = options.pointer || '#';
  for (let depth = 0; depth <= maxDepth; depth += 1) {
    if (!isPlainObject(current) || typeof current.$ref !== 'string') {
      return { schema: current, pointer, chain, cyclic: false };
    }
    if (chain.some((entry) => entry.ref === current.$ref)) {
      return { schema: current, pointer, chain, cyclic: true, error: 'cyclic-ref', message: `Cyclic $ref chain involving ${current.$ref}` };
    }
    chain.push({ ref: current.$ref, pointer });
    const resolved = resolveLocalRef(root, current.$ref);
    if (resolved.error) return { schema: undefined, pointer, chain, cyclic: false, ...resolved };
    current = resolved.value;
    pointer = resolved.pointer;
  }
  return { schema: current, pointer, chain, cyclic: true, error: 'ref-depth-exceeded', message: `$ref resolution exceeded ${maxDepth} hops` };
}

function normalizeTypes(schema) {
  if (!isPlainObject(schema)) return [];
  const explicit = schema.type;
  const types = new Set();
  if (typeof explicit === 'string') types.add(explicit);
  if (Array.isArray(explicit)) explicit.filter((item) => typeof item === 'string').forEach((item) => types.add(item));
  if (schema.nullable === true && types.size) types.add('null');
  if (!types.size) {
    if (schema.properties || schema.required || schema.additionalProperties !== undefined) types.add('object');
    else if (schema.items || schema.prefixItems || schema.minItems !== undefined || schema.maxItems !== undefined) types.add('array');
    else if (schema.minimum !== undefined || schema.maximum !== undefined || schema.multipleOf !== undefined) types.add('number');
    else if (schema.minLength !== undefined || schema.maxLength !== undefined || schema.pattern !== undefined) types.add('string');
  }
  if (types.has('integer')) types.add('number');
  return [...types];
}

function typeOfValue(value) {
  if (value === null) return 'null';
  if (Array.isArray(value)) return 'array';
  if (typeof value === 'number') return Number.isInteger(value) ? 'integer' : 'number';
  return typeof value;
}

function acceptsType(types, valueType) {
  if (!types.length) return true;
  return types.includes(valueType) || (valueType === 'integer' && types.includes('number'));
}

function uniqueBy(items, keyFn) {
  const seen = new Set();
  const out = [];
  for (const item of items) {
    const key = keyFn(item);
    if (!seen.has(key)) {
      seen.add(key);
      out.push(item);
    }
  }
  return out;
}

function safeJsonParse(text, label = 'JSON input') {
  try {
    return { value: JSON.parse(text) };
  } catch (error) {
    return { error: `${label} is malformed JSON: ${error.message}` };
  }
}

function objectIdFactory() {
  const ids = new WeakMap();
  let next = 1;
  return (object) => {
    if (!object || typeof object !== 'object') return `primitive:${String(object)}`;
    if (!ids.has(object)) ids.set(object, next += 1);
    return ids.get(object);
  };
}

module.exports = {
  isPlainObject,
  deepClone,
  stableStringify,
  deepEqual,
  escapePointerSegment,
  unescapePointerSegment,
  joinPointer,
  dataPath,
  resolveLocalRef,
  dereference,
  normalizeTypes,
  typeOfValue,
  acceptsType,
  uniqueBy,
  safeJsonParse,
  objectIdFactory
};

return module.exports;})();
modules.validate=(()=>{const module={};
'use strict';

const {
  isPlainObject,
  deepEqual,
  dataPath,
  joinPointer,
  dereference,
  typeOfValue,
  objectIdFactory
} = modules.schemaUtils;

const UNSUPPORTED_KEYWORDS = new Map([
  ['pattern', 'Regular expressions are never executed; pattern is reported but not validated'],
  ['patternProperties', 'Regular expressions are never executed; patternProperties is reported but not validated'],
  ['unevaluatedProperties', 'unevaluatedProperties requires full annotation flow control and is not supported'],
  ['unevaluatedItems', 'unevaluatedItems requires full annotation flow control and is not supported'],
  ['contains', 'contains is not supported'],
  ['minContains', 'minContains is not supported'],
  ['maxContains', 'maxContains is not supported'],
  ['dependencies', 'dependencies is not supported; use dependentRequired or dependentSchemas'],
  ['dependentSchemas', 'dependentSchemas is not supported'],
  ['contentEncoding', 'content decoding is not supported'],
  ['contentMediaType', 'content media validation is not supported'],
  ['contentSchema', 'embedded content schema validation is not supported'],
  ['discriminator', 'OpenAPI discriminator resolution is not supported']
]);

function explicitTypes(schema) {
  const types = new Set();
  if (typeof schema.type === 'string') types.add(schema.type);
  if (Array.isArray(schema.type)) schema.type.forEach((type) => { if (typeof type === 'string') types.add(type); });
  if (schema.nullable === true && types.size) types.add('null');
  return [...types];
}

function typeMatches(types, actual) {
  if (!types.length) return true;
  return types.includes(actual) || (actual === 'integer' && types.includes('number'));
}

function validateJsonSchema(instance, schema, options = {}) {
  const rootSchema = schema;
  const errors = [];
  const warnings = [];
  const unsupportedKeys = new Set();
  const schemaIds = objectIdFactory();
  const maxDepth = options.maxDepth ?? 200;
  let truncated = false;

  function diagnostic(list, code, message, instancePath, schemaPath, details) {
    const entry = { code, message, path: instancePath, instancePath, schemaPath };
    if (details !== undefined) entry.details = details;
    list.push(entry);
  }

  function error(code, message, instancePath, schemaPath, details) {
    diagnostic(errors, code, message, instancePath, schemaPath, details);
  }

  function warnUnsupported(keyword, schemaPath) {
    const key = `${schemaPath}:${keyword}`;
    if (unsupportedKeys.has(key)) return;
    unsupportedKeys.add(key);
    diagnostic(warnings, 'unsupported-keyword', UNSUPPORTED_KEYWORDS.get(keyword), '$', schemaPath, { keyword });
  }

  function validateQuietly(value, subschema, instancePath, schemaPath, activePairs, schemaStack, valueStack, depth) {
    const beforeErrors = errors.length;
    validateValue(value, subschema, instancePath, schemaPath, activePairs, schemaStack, valueStack, depth, false);
    const produced = errors.slice(beforeErrors);
    const valid = produced.length === 0;
    errors.length = beforeErrors;
    // Branch mismatch details are noisy for anyOf/oneOf, but malformed schemas and
    // unresolvable references are contract defects and must never be hidden.
    const structuralCodes = new Set(['malformed-schema', 'malformed-ref', 'external-ref-unsupported', 'unsupported-ref', 'unresolved-ref', 'cyclic-ref', 'ref-depth-exceeded', 'max-depth-exceeded']);
    for (const item of produced) {
      if (structuralCodes.has(item.code)) errors.push(item);
    }
    return valid;
  }

  function validateValue(value, inputSchema, instancePath, schemaPath, activePairs, schemaStack, valueStack, depth, quiet = false) {
    if (depth > maxDepth) {
      if (!truncated) {
        truncated = true;
        if (!quiet) error('max-depth-exceeded', `Validation exceeded the safety depth of ${maxDepth}`, instancePath, schemaPath);
      }
      return false;
    }

    let current = inputSchema;
    let currentSchemaPath = schemaPath;

    if (isPlainObject(current) && typeof current.$ref === 'string') {
      const resolved = dereference(current, rootSchema, { pointer: currentSchemaPath });
      if (resolved.error) {
        if (!quiet) error(resolved.error, resolved.message, instancePath, currentSchemaPath, { ref: current.$ref });
        return false;
      }
      const target = resolved.schema;
      const targetPath = resolved.pointer;
      const siblings = { ...current };
      delete siblings.$ref;
      let ok = validateValue(value, target, instancePath, targetPath, activePairs, schemaStack, valueStack, depth + 1, quiet);
      if (Object.keys(siblings).length) {
        ok = validateValue(value, siblings, instancePath, currentSchemaPath, activePairs, schemaStack, valueStack, depth + 1, quiet) && ok;
      }
      return ok;
    }

    if (typeof current === 'boolean') {
      if (!current && !quiet) error('false-schema', 'The schema is false and accepts no value', instancePath, currentSchemaPath);
      return current;
    }
    if (!isPlainObject(current)) {
      if (!quiet) error('malformed-schema', 'Schema must be an object or boolean', instancePath, currentSchemaPath, { schemaType: typeOfValue(current) });
      return false;
    }

    const pair = `${schemaIds(current)}@${instancePath}`;
    if (activePairs.has(pair)) {
      if (!quiet) error('cyclic-ref-validation', 'A recursive schema was applied repeatedly to the same instance location; validation stopped safely', instancePath, currentSchemaPath);
      return false;
    }

    const isObjectValue = value !== null && typeof value === 'object';
    const valueAlreadySeen = isObjectValue && valueStack.has(value) && ![...activePairs].some(p=>p.endsWith("@"+instancePath));
    if (valueAlreadySeen) {
      if (!quiet) error('cyclic-instance', 'The instance object graph contains a cycle and cannot be validated as JSON', instancePath, currentSchemaPath);
      return false;
    }

    schemaStack.add(current);
    activePairs.add(pair);
    if (isObjectValue) valueStack.add(value);

    let valid = true;
    const fail = (code, message, details) => {
      valid = false;
      if (!quiet) error(code, message, instancePath, currentSchemaPath, details);
    };

    try {
      for (const [keyword, reason] of UNSUPPORTED_KEYWORDS) {
        if (Object.prototype.hasOwnProperty.call(current, keyword) && !quiet) warnUnsupported(keyword, currentSchemaPath);
      }

      const types = explicitTypes(current);
      if (typeof current.type !== 'undefined' && !types.length) {
        fail('malformed-schema', 'type must be a string or an array of strings', { type: current.type });
      }
      const actualType = typeOfValue(value);
      if (!typeMatches(types, actualType)) {
        fail('type', `Expected ${types.join(' or ')}, got ${actualType}`, { expected: types, actual: actualType });
      }

      if (Object.prototype.hasOwnProperty.call(current, 'const') && !deepEqual(value, current.const)) {
        fail('const', `Value must equal ${JSON.stringify(current.const)}`, { expected: current.const });
      }
      if (Array.isArray(current.enum)) {
        if (!current.enum.length) fail('malformed-schema', 'enum must contain at least one value');
        else if (!current.enum.some((candidate) => deepEqual(candidate, value))) {
          fail('enum', `Value must be one of ${current.enum.map((item) => JSON.stringify(item)).join(', ')}`, { allowed: current.enum });
        }
      } else if (current.enum !== undefined) {
        fail('malformed-schema', 'enum must be an array', { enum: current.enum });
      }

      if (typeof value === 'number' && Number.isFinite(value)) {
        if (typeof current.minimum === 'number' && value < current.minimum) {
          fail('minimum', `Value ${value} is below minimum ${current.minimum}`, { minimum: current.minimum, actual: value });
        }
        if (typeof current.maximum === 'number' && value > current.maximum) {
          fail('maximum', `Value ${value} is above maximum ${current.maximum}`, { maximum: current.maximum, actual: value });
        }
        if (typeof current.exclusiveMinimum === 'number' && value <= current.exclusiveMinimum) {
          fail('exclusiveMinimum', `Value ${value} must be greater than ${current.exclusiveMinimum}`, { exclusiveMinimum: current.exclusiveMinimum, actual: value });
        }
        if (typeof current.exclusiveMaximum === 'number' && value >= current.exclusiveMaximum) {
          fail('exclusiveMaximum', `Value ${value} must be less than ${current.exclusiveMaximum}`, { exclusiveMaximum: current.exclusiveMaximum, actual: value });
        }
        if (typeof current.multipleOf === 'number') {
          const quotient = value / current.multipleOf;
          if (!Number.isFinite(quotient) || Math.abs(quotient - Math.round(quotient)) > 1e-10) {
            fail('multipleOf', `Value ${value} is not a multiple of ${current.multipleOf}`, { multipleOf: current.multipleOf, actual: value });
          }
        }
      }

      if (typeof value === 'string') {
        const length = Array.from(value).length;
        if (typeof current.minLength === 'number' && length < current.minLength) {
          fail('minLength', `String length ${length} is below minLength ${current.minLength}`, { minLength: current.minLength, actual: length });
        }
        if (typeof current.maxLength === 'number' && length > current.maxLength) {
          fail('maxLength', `String length ${length} exceeds maxLength ${current.maxLength}`, { maxLength: current.maxLength, actual: length });
        }
      }

      if (Array.isArray(value)) {
        if (typeof current.minItems === 'number' && value.length < current.minItems) {
          fail('minItems', `Array length ${value.length} is below minItems ${current.minItems}`, { minItems: current.minItems, actual: value.length });
        }
        if (typeof current.maxItems === 'number' && value.length > current.maxItems) {
          fail('maxItems', `Array length ${value.length} exceeds maxItems ${current.maxItems}`, { maxItems: current.maxItems, actual: value.length });
        }
        if (current.uniqueItems === true) {
          for (let left = 0; left < value.length; left += 1) {
            for (let right = left + 1; right < value.length; right += 1) {
              if (deepEqual(value[left], value[right])) {
                fail('uniqueItems', `Array items at indexes ${left} and ${right} are duplicates`, { indexes: [left, right] });
                left = value.length;
                break;
              }
            }
          }
        }

        if (Array.isArray(current.prefixItems)) {
          current.prefixItems.forEach((itemSchema, index) => {
            if (index < value.length) {
              const childValid = validateValue(value[index], itemSchema, dataPath(instancePath, index), joinPointer(joinPointer(currentSchemaPath, 'prefixItems'), index), activePairs, schemaStack, valueStack, depth + 1, quiet);
              valid = childValid && valid;
            }
          });
        }
        if (Array.isArray(current.items)) {
          current.items.forEach((itemSchema, index) => {
            if (index < value.length) {
              const childValid = validateValue(value[index], itemSchema, dataPath(instancePath, index), joinPointer(joinPointer(currentSchemaPath, 'items'), index), activePairs, schemaStack, valueStack, depth + 1, quiet);
              valid = childValid && valid;
            }
          });
        } else if (current.items !== undefined) {
          const start = Array.isArray(current.prefixItems) ? current.prefixItems.length : 0;
          for (let index = start; index < value.length; index += 1) {
            const childValid = validateValue(value[index], current.items, dataPath(instancePath, index), joinPointer(currentSchemaPath, 'items'), activePairs, schemaStack, valueStack, depth + 1, quiet);
            valid = childValid && valid;
          }
        }
      }

      if (isPlainObject(value)) {
        const keys = Object.keys(value);
        if (typeof current.minProperties === 'number' && keys.length < current.minProperties) {
          fail('minProperties', `Object has ${keys.length} properties, below minProperties ${current.minProperties}`, { minProperties: current.minProperties, actual: keys.length });
        }
        if (typeof current.maxProperties === 'number' && keys.length > current.maxProperties) {
          fail('maxProperties', `Object has ${keys.length} properties, above maxProperties ${current.maxProperties}`, { maxProperties: current.maxProperties, actual: keys.length });
        }
        if (Array.isArray(current.required)) {
          for (const requiredKey of current.required) {
            if (typeof requiredKey === 'string' && !Object.prototype.hasOwnProperty.call(value, requiredKey)) {
              fail('required', `Missing required property ${JSON.stringify(requiredKey)}`, { property: requiredKey });
            }
          }
        } else if (current.required !== undefined) {
          fail('malformed-schema', 'required must be an array of property names', { required: current.required });
        }

        const properties = isPlainObject(current.properties) ? current.properties : {};
        for (const [key, propertySchema] of Object.entries(properties)) {
          if (Object.prototype.hasOwnProperty.call(value, key)) {
            const childValid = validateValue(value[key], propertySchema, dataPath(instancePath, key), joinPointer(joinPointer(currentSchemaPath, 'properties'), key), activePairs, schemaStack, valueStack, depth + 1, quiet);
            valid = childValid && valid;
          }
        }

        const additionalKeys = keys.filter((key) => !Object.prototype.hasOwnProperty.call(properties, key));
        if (current.additionalProperties === false && additionalKeys.length) {
          fail('additionalProperties', `Additional properties are not allowed: ${additionalKeys.map((key) => JSON.stringify(key)).join(', ')}`, { properties: additionalKeys });
        } else if (isPlainObject(current.additionalProperties) || typeof current.additionalProperties === 'boolean') {
          for (const key of additionalKeys) {
            const childValid = validateValue(value[key], current.additionalProperties, dataPath(instancePath, key), joinPointer(currentSchemaPath, 'additionalProperties'), activePairs, schemaStack, valueStack, depth + 1, quiet);
            valid = childValid && valid;
          }
        }

        if (isPlainObject(current.dependentRequired)) {
          for (const [trigger, dependencies] of Object.entries(current.dependentRequired)) {
            if (Object.prototype.hasOwnProperty.call(value, trigger) && Array.isArray(dependencies)) {
              for (const dependency of dependencies) {
                if (!Object.prototype.hasOwnProperty.call(value, dependency)) {
                  fail('dependentRequired', `Property ${JSON.stringify(trigger)} requires property ${JSON.stringify(dependency)}`, { trigger, dependency });
                }
              }
            }
          }
        }

        if (isPlainObject(current.propertyNames)) {
          for (const key of keys) {
            const keyValid = validateValue(key, current.propertyNames, `${instancePath}<property:${JSON.stringify(key)}>`, joinPointer(currentSchemaPath, 'propertyNames'), activePairs, schemaStack, valueStack, depth + 1, quiet);
            valid = keyValid && valid;
          }
        }
      }

      if (Array.isArray(current.allOf)) {
        current.allOf.forEach((branch, index) => {
          const childValid = validateValue(value, branch, instancePath, joinPointer(joinPointer(currentSchemaPath, 'allOf'), index), activePairs, schemaStack, valueStack, depth + 1, quiet);
          valid = childValid && valid;
        });
      }
      if (Array.isArray(current.anyOf)) {
        const matches = current.anyOf.filter((branch, index) => validateQuietly(value, branch, instancePath, joinPointer(joinPointer(currentSchemaPath, 'anyOf'), index), new Set(activePairs), new Set(schemaStack), new Set(valueStack), depth + 1)).length;
        if (!matches) {
          fail('anyOf', 'Value does not match any anyOf branch', { branches: current.anyOf.length });
        }
      }
      if (Array.isArray(current.oneOf)) {
        const matches = current.oneOf.filter((branch, index) => validateQuietly(value, branch, instancePath, joinPointer(joinPointer(currentSchemaPath, 'oneOf'), index), new Set(activePairs), new Set(schemaStack), new Set(valueStack), depth + 1)).length;
        if (matches !== 1) {
          fail('oneOf', `Value must match exactly one oneOf branch; matched ${matches}`, { matches, branches: current.oneOf.length });
        }
      }
      if (current.not !== undefined) {
        const matches = validateQuietly(value, current.not, instancePath, joinPointer(currentSchemaPath, 'not'), new Set(activePairs), new Set(schemaStack), new Set(valueStack), depth + 1);
        if (matches) fail('not', 'Value matches the forbidden not schema');
      }
      if (current.if !== undefined) {
        const condition = validateQuietly(value, current.if, instancePath, joinPointer(currentSchemaPath, 'if'), new Set(activePairs), new Set(schemaStack), new Set(valueStack), depth + 1);
        if (condition && current.then !== undefined) {
          const childValid = validateValue(value, current.then, instancePath, joinPointer(currentSchemaPath, 'then'), activePairs, schemaStack, valueStack, depth + 1, quiet);
          valid = childValid && valid;
        }
        if (!condition && current.else !== undefined) {
          const childValid = validateValue(value, current.else, instancePath, joinPointer(currentSchemaPath, 'else'), activePairs, schemaStack, valueStack, depth + 1, quiet);
          valid = childValid && valid;
        }
      }
    } finally {
      schemaStack.delete(current);
      activePairs.delete(pair);
      if (isObjectValue) valueStack.delete(value);
    }

    return valid;
  }

  validateValue(instance, rootSchema, '$', '#', new Set(), new Set(), new Set(), 0, false);
  const diagnostics = [...errors, ...warnings];
  return {
    valid: errors.length === 0,
    complete: warnings.length === 0,
    errors,
    warnings,
    diagnostics,
    unsupported: warnings.filter((item) => item.code === 'unsupported-keyword')
  };
}

module.exports = {
  validateJsonSchema,
  validate: validateJsonSchema
};


return module.exports;})();
modules.fixtures=(()=>{const module={};
'use strict';

const {
  isPlainObject,
  deepClone,
  deepEqual,
  stableStringify,
  dereference
} = modules.schemaUtils;
const { validateJsonSchema } = modules.validate;

const UNABLE = Symbol('unable-to-generate');

function typesOf(schema) {
  const types = [];
  if (typeof schema.type === 'string') types.push(schema.type);
  if (Array.isArray(schema.type)) types.push(...schema.type.filter((type) => typeof type === 'string'));
  if (!types.length) {
    if (schema.properties || schema.required || schema.additionalProperties !== undefined) types.push('object');
    else if (schema.items || schema.prefixItems || schema.minItems !== undefined || schema.maxItems !== undefined) types.push('array');
    else if (schema.minimum !== undefined || schema.maximum !== undefined || schema.multipleOf !== undefined) types.push('number');
    else if (schema.minLength !== undefined || schema.maxLength !== undefined || schema.pattern !== undefined) types.push('string');
  }
  if (schema.nullable === true && types.length && !types.includes('null')) types.push('null');
  return [...new Set(types)];
}

function parsePath(path) {
  if (path === '$') return [];
  const parts = [];
  const pattern = /(?:\.([A-Za-z_$][A-Za-z0-9_$]*))|(?:\[(\d+|"(?:[^"\\]|\\.)*")\])/g;
  let match;
  let consumed = 1;
  while ((match = pattern.exec(path))) {
    consumed += match[0].length;
    if (match[1] !== undefined) parts.push(match[1]);
    else if (match[2].startsWith('"')) parts.push(JSON.parse(match[2]));
    else parts.push(Number(match[2]));
  }
  return consumed === path.length ? parts : null;
}

function setAtPath(root, path, value) {
  const parts = parsePath(path);
  if (!parts) return false;
  if (!parts.length) return value;
  let current = root;
  for (let index = 0; index < parts.length - 1; index += 1) {
    current = current && current[parts[index]];
    if (!current || typeof current !== 'object') return false;
  }
  current[parts[parts.length - 1]] = value;
  return true;
}

function deleteAtPath(root, path) {
  const parts = parsePath(path);
  if (!parts || !parts.length) return false;
  let current = root;
  for (let index = 0; index < parts.length - 1; index += 1) {
    current = current && current[parts[index]];
    if (!current || typeof current !== 'object') return false;
  }
  delete current[parts[parts.length - 1]];
  return true;
}

function wrongValueForType(type) {
  const examples = {
    string: 7,
    number: 'not-a-number',
    integer: 'not-an-integer',
    boolean: 'not-a-boolean',
    object: [],
    array: {},
    null: 'not-null'
  };
  return examples[type] !== undefined ? examples[type] : null;
}

function invalidEnumValue(enumValues) {
  const candidates = ['__contract_toolkit_invalid__', -999999, false, null, [], {}];
  return candidates.find((candidate) => !enumValues.some((value) => deepEqual(value, candidate))) || Symbol('invalid');
}

function generateBoundaryFixturesDetailed(schema, options = {}) {
  const warnings = [];
  const errors = [];
  const maxDepth = options.maxDepth ?? 60;
  const maxFixtures = options.maxFixtures ?? 80;
  const rootSchema = schema;

  function warn(code, message, schemaPath) {
    warnings.push({ code, message, schemaPath });
  }

  function resolve(schemaNode, schemaPath) {
    if (!isPlainObject(schemaNode) || typeof schemaNode.$ref !== 'string') return { schema: schemaNode, pointer: schemaPath };
    const resolved = dereference(schemaNode, rootSchema, { pointer: schemaPath, maxDepth: 50 });
    if (resolved.error) return { error: resolved.error, message: resolved.message, ref: schemaNode.$ref, schemaPath };
    return { schema: resolved.schema, pointer: resolved.pointer };
  }

  function numberFor(schemaNode, integer) {
    let lower = typeof schemaNode.minimum === 'number' ? schemaNode.minimum : undefined;
    let upper = typeof schemaNode.maximum === 'number' ? schemaNode.maximum : undefined;
    if (typeof schemaNode.exclusiveMinimum === 'number') lower = schemaNode.exclusiveMinimum + (integer ? 1 : 0.001);
    if (typeof schemaNode.exclusiveMaximum === 'number') upper = schemaNode.exclusiveMaximum - (integer ? 1 : 0.001);
    let value = lower !== undefined ? lower : 0;
    if (upper !== undefined && value > upper) value = upper;
    if (typeof schemaNode.multipleOf === 'number' && schemaNode.multipleOf > 0) {
      value = Math.ceil(value / schemaNode.multipleOf) * schemaNode.multipleOf;
      if (upper !== undefined && value > upper) value = Math.floor(upper / schemaNode.multipleOf) * schemaNode.multipleOf;
    }
    if (integer) value = Math.round(value);
    if (lower !== undefined && value < lower) value = Math.ceil(lower);
    if (upper !== undefined && value > upper) value = Math.floor(upper);
    if ((lower !== undefined && value < lower) || (upper !== undefined && value > upper)) return UNABLE;
    return integer ? Math.trunc(value) : Number(value.toFixed(6));
  }

  function generateValid(inputSchema, schemaPath, depth, activeSchemas) {
    if (depth > maxDepth) {
      warn('fixture-depth-exceeded', `Positive fixture generation reached depth ${maxDepth}`, schemaPath);
      return UNABLE;
    }
    const resolved = resolve(inputSchema, schemaPath);
    if (resolved.error) {
      warn(resolved.error, `Could not resolve reference while generating fixture: ${resolved.message}`, schemaPath);
      return UNABLE;
    }
    const current = resolved.schema;
    const currentPath = resolved.pointer;
    if (typeof current === 'boolean') return current ? {} : UNABLE;
    if (!isPlainObject(current)) {
      warn('malformed-schema', 'Fixture generation encountered a schema that was not an object or boolean', schemaPath);
      return UNABLE;
    }
    const activeCount = activeSchemas.get(current) || 0;
    if (activeCount >= 1) {
      warn('recursive-schema-truncated', 'A recursive schema was truncated while generating a finite positive fixture', currentPath);
      return UNABLE;
    }
    activeSchemas.set(current, activeCount + 1);
    try {
      if (Object.prototype.hasOwnProperty.call(current, 'const')) return deepClone(current.const);
      if (Array.isArray(current.enum) && current.enum.length) return deepClone(current.enum[0]);
      if (current.pattern !== undefined) {
        warn('pattern-not-satisfied-by-generation', 'Regular expressions are never executed; generated strings are not guaranteed to satisfy pattern', currentPath);
      }

      const compositionKinds = ['allOf', 'anyOf', 'oneOf'].filter((keyword) => Array.isArray(current[keyword]) && current[keyword].length);
      if (compositionKinds.length) {
        if (current.allOf) {
          // Merge object branches where possible. Non-object allOf synthesis is intentionally conservative.
          const branches = current.allOf.map((branch, index) => generateValid(branch, `${currentPath}/allOf/${index}`, depth + 1, activeSchemas));
          if (branches.some((branch) => branch === UNABLE)) return UNABLE;
          if (branches.every((branch) => isPlainObject(branch))) return Object.assign({}, ...branches);
          return branches[0];
        }
        const union = current.anyOf || current.oneOf;
        for (let index = 0; index < union.length; index += 1) {
          const candidate = generateValid(union[index], `${currentPath}/${current.anyOf ? 'anyOf' : 'oneOf'}/${index}`, depth + 1, activeSchemas);
          if (candidate !== UNABLE) return candidate;
        }
        return UNABLE;
      }

      const types = typesOf(current);
      const type = types[0] || 'object';
      if (type === 'null') return null;
      if (type === 'boolean') return true;
      if (type === 'integer') return numberFor(current, true);
      if (type === 'number') return numberFor(current, false);
      if (type === 'string') {
        const min = typeof current.minLength === 'number' ? current.minLength : 1;
        const max = typeof current.maxLength === 'number' ? current.maxLength : Math.max(min, 8);
        if (min > max) return UNABLE;
        const length = Math.max(0, min);
        return 'a'.repeat(length);
      }
      if (type === 'array') {
        const min = typeof current.minItems === 'number' ? current.minItems : 0;
        const max = typeof current.maxItems === 'number' ? current.maxItems : Math.max(min, current.items === undefined ? 0 : 1);
        if (min > max) return UNABLE;
        const desired = Math.max(min, current.items === undefined && !Array.isArray(current.prefixItems) ? 0 : 1);
        if (desired > max) return UNABLE;
        const output = [];
        if (Array.isArray(current.prefixItems)) {
          for (let index = 0; index < Math.max(desired, current.prefixItems.length); index += 1) {
            const itemSchema = current.prefixItems[index] || current.items;
            if (itemSchema === undefined) break;
            const item = generateValid(itemSchema, `${currentPath}/prefixItems/${index}`, depth + 1, activeSchemas);
            if (item === UNABLE) return UNABLE;
            output.push(item);
          }
        } else {
          const itemSchema = Array.isArray(current.items) ? undefined : current.items;
          for (let index = 0; index < desired; index += 1) {
            const item = itemSchema === undefined ? {} : generateValid(itemSchema, `${currentPath}/items`, depth + 1, activeSchemas);
            if (item === UNABLE) return UNABLE;
            output.push(item);
          }
        }
        return output;
      }

      const output = {};
      const properties = isPlainObject(current.properties) ? current.properties : {};
      const required = new Set(Array.isArray(current.required) ? current.required : []);
      for (const [key, propertySchema] of Object.entries(properties)) {
        const child = generateValid(propertySchema, `${currentPath}/properties/${key}`, depth + 1, activeSchemas);
        if (child === UNABLE) {
          if (required.has(key)) return UNABLE;
        } else {
          output[key] = child;
        }
      }
      for (const key of required) {
        if (!(key in output) && !(key in properties)) {
          warn('required-property-without-schema', `Required property ${key} has no schema; generated null`, currentPath);
          output[key] = null;
        }
      }
      return output;
    } finally {
      if (activeCount) activeSchemas.set(current, activeCount);
      else activeSchemas.delete(current);
    }
  }

  const positiveData = generateValid(schema, '#', 0, new Map());
  const fixtures = [];
  const seen = new Set();

  function validationFor(data) {
    return validateJsonSchema(data, rootSchema, { maxDepth });
  }

  function pushFixture(entry) {
    if (fixtures.length >= maxFixtures) return;
    const key = `${entry.kind}:${entry.name}:${stableStringify(entry.data)}`;
    if (seen.has(key)) return;
    seen.add(key);
    const validation = validationFor(entry.data);
    const expectedValid = entry.kind === 'positive';
    const confidence = validation.warnings.length ? 'limited' : 'high';
    fixtures.push({
      ...entry,
      expected: expectedValid ? 'valid' : 'invalid',
      valid: expectedValid,
      observedValid: validation.valid,
      confidence,
      validationDiagnostics: validation.errors.slice(0, 5)
    });
  }

  if (positiveData === UNABLE) {
    errors.push({ code: 'positive-fixture-unavailable', message: 'A finite positive fixture could not be generated. The schema may be unsatisfiable, malformed, cyclic in a required position, or use unsupported constraints.' });
  } else {
    pushFixture({
      name: 'positive/baseline-valid',
      kind: 'positive',
      path: '$',
      mutation: 'none',
      rationale: 'Generated value intended to satisfy the schema',
      data: positiveData
    });

    function mutateClone(path, value) {
      const clone = deepClone(positiveData);
      if (parsePath(path) && !parsePath(path).length) return value;
      return setAtPath(clone, path, value) ? clone : UNABLE;
    }

    function addNegative(name, path, data, rationale) {
      if (data === UNABLE) return;
      pushFixture({ name: `negative/${name}`, kind: 'negative', path, mutation: name, rationale, data });
    }

    function boundaryMutations(inputSchema, schemaPath, dataPath, depth, activeSchemas) {
      if (depth > maxDepth || fixtures.length >= maxFixtures) return;
      const resolved = resolve(inputSchema, schemaPath);
      if (resolved.error) return;
      const current = resolved.schema;
      if (!isPlainObject(current)) return;
      const activeCount = activeSchemas.get(current) || 0;
      if (activeCount >= 1) return;
      activeSchemas.set(current, activeCount + 1);
      try {
        const types = typesOf(current);
        const primaryType = types[0];
        if (primaryType) {
          addNegative(`wrong-type-at-${dataPath.replace(/[^A-Za-z0-9]+/g, '-')}`, dataPath, mutateClone(dataPath, wrongValueForType(primaryType)), `Replace value with a value incompatible with type ${primaryType}`);
        }
        if (Array.isArray(current.enum) && current.enum.length) {
          const invalid = invalidEnumValue(current.enum);
          if (typeof invalid !== 'symbol') addNegative(`invalid-enum-at-${dataPath.replace(/[^A-Za-z0-9]+/g, '-')}`, dataPath, mutateClone(dataPath, invalid), 'Use a value outside the enum');
        }
        if (typeof current.minimum === 'number') {
          addNegative(`below-minimum-at-${dataPath.replace(/[^A-Za-z0-9]+/g, '-')}`, dataPath, mutateClone(dataPath, current.minimum - 1), `Use a value below minimum ${current.minimum}`);
          pushFixture({
            name: `positive/at-minimum-${dataPath.replace(/[^A-Za-z0-9]+/g, '-')}`,
            kind: 'positive', path: dataPath, mutation: 'at-minimum', rationale: `Use exact minimum ${current.minimum}`,
            data: mutateClone(dataPath, current.minimum)
          });
        }
        if (typeof current.maximum === 'number') {
          addNegative(`above-maximum-at-${dataPath.replace(/[^A-Za-z0-9]+/g, '-')}`, dataPath, mutateClone(dataPath, current.maximum + 1), `Use a value above maximum ${current.maximum}`);
          pushFixture({
            name: `positive/at-maximum-${dataPath.replace(/[^A-Za-z0-9]+/g, '-')}`,
            kind: 'positive', path: dataPath, mutation: 'at-maximum', rationale: `Use exact maximum ${current.maximum}`,
            data: mutateClone(dataPath, current.maximum)
          });
        }
        if (typeof current.exclusiveMinimum === 'number') {
          addNegative(`at-exclusive-minimum-${dataPath.replace(/[^A-Za-z0-9]+/g, '-')}`, dataPath, mutateClone(dataPath, current.exclusiveMinimum), `Use the forbidden exclusiveMinimum boundary ${current.exclusiveMinimum}`);
        }
        if (typeof current.exclusiveMaximum === 'number') {
          addNegative(`at-exclusive-maximum-${dataPath.replace(/[^A-Za-z0-9]+/g, '-')}`, dataPath, mutateClone(dataPath, current.exclusiveMaximum), `Use the forbidden exclusiveMaximum boundary ${current.exclusiveMaximum}`);
        }
        if (typeof current.minLength === 'number' && current.minLength > 0) {
          addNegative(`below-minLength-${dataPath.replace(/[^A-Za-z0-9]+/g, '-')}`, dataPath, mutateClone(dataPath, 'a'.repeat(current.minLength - 1)), `Use a string shorter than minLength ${current.minLength}`);
        }
        if (typeof current.maxLength === 'number') {
          addNegative(`above-maxLength-${dataPath.replace(/[^A-Za-z0-9]+/g, '-')}`, dataPath, mutateClone(dataPath, 'a'.repeat(current.maxLength + 1)), `Use a string longer than maxLength ${current.maxLength}`);
        }
        if (typeof current.minItems === 'number' && current.minItems > 0) {
          addNegative(`below-minItems-${dataPath.replace(/[^A-Za-z0-9]+/g, '-')}`, dataPath, mutateClone(dataPath, []), `Use fewer items than minItems ${current.minItems}`);
        }
        if (typeof current.maxItems === 'number') {
          addNegative(`above-maxItems-${dataPath.replace(/[^A-Za-z0-9]+/g, '-')}`, dataPath, mutateClone(dataPath, Array.from({ length: current.maxItems + 1 }, () => null)), `Use more items than maxItems ${current.maxItems}`);
        }

        if (isPlainObject(current.properties)) {
          const required = new Set(Array.isArray(current.required) ? current.required : []);
          for (const key of required) {
            const clone = deepClone(positiveData);
            const propertyPath = `${dataPath}.${key}`;
            if (deleteAtPath(clone, propertyPath)) {
              addNegative(`missing-required-${key}`, propertyPath, clone, `Remove required property ${key}`);
            }
          }
          for (const [key, propertySchema] of Object.entries(current.properties)) {
            boundaryMutations(propertySchema, `${schemaPath}/properties/${key}`, `${dataPath}.${key}`, depth + 1, activeSchemas);
          }
        }
        if (current.additionalProperties === false) {
          const clone = deepClone(positiveData);
          if (setAtPath(clone, dataPath === '$' ? '$.extraContractToolkitProperty' : `${dataPath}.extraContractToolkitProperty`, true)) {
            addNegative(`additional-property-at-${dataPath.replace(/[^A-Za-z0-9]+/g, '-')}`, dataPath, clone, 'Add a property forbidden by additionalProperties:false');
          }
        }
        if (current.items !== undefined && !Array.isArray(current.items)) {
          boundaryMutations(current.items, `${schemaPath}/items`, `${dataPath}[0]`, depth + 1, activeSchemas);
        }
        for (const keyword of ['allOf', 'anyOf', 'oneOf']) {
          if (Array.isArray(current[keyword]) && current[keyword].length) {
            // Positive data is drawn from a branch, but mutating through every union branch can
            // create false positives. Only allOf applies conjunctively to every instance.
            if (keyword === 'allOf') current[keyword].forEach((branch, index) => boundaryMutations(branch, `${schemaPath}/allOf/${index}`, dataPath, depth + 1, activeSchemas));
            else warn('union-boundaries-not-enumerated', `Boundary mutations inside ${keyword} are not exhaustively enumerated`, schemaPath);
          }
        }
      } finally {
        if (activeCount) activeSchemas.set(current, activeCount);
        else activeSchemas.delete(current);
      }
    }

    boundaryMutations(schema, '#', '$', 0, new Map());
  }

  return { fixtures, warnings, errors };
}

function generateBoundaryFixtures(schema, options = {}) {
  const detailed = generateBoundaryFixturesDetailed(schema, options);
  return options.detailed ? detailed : detailed.fixtures;
}

module.exports = {
  generateBoundaryFixtures,
  generateFixtures: generateBoundaryFixtures,
  generateBoundaryFixturesDetailed
};

return module.exports;})();
modules.diff=(()=>{const module={};
'use strict';

const {
  isPlainObject,
  deepEqual,
  stableStringify,
  dereference,
  objectIdFactory
} = modules.schemaUtils;

const METHODS = ['get', 'put', 'post', 'delete', 'options', 'head', 'patch', 'trace'];

function canonicalPath(path) {
  return String(path).replace(/\{[^/{}]+\}/g, '{}');
}

function schemaTypes(schema) {
  if (!isPlainObject(schema)) return [];
  const types = new Set();
  if (typeof schema.type === 'string') types.add(schema.type);
  if (Array.isArray(schema.type)) schema.type.forEach((type) => { if (typeof type === 'string') types.add(type); });
  if (schema.nullable === true && types.size) types.add('null');
  return [...types];
}

function compareOpenApiContracts(oldSpec, newSpec, options = {}) {
  const changes = [];
  const unsupported = [];
  const errors = [];
  const schemaIds = objectIdFactory();
  const maxDepth = options.maxDepth ?? 100;

  function addChange(entry) {
    changes.push({
      severity: 'info',
      kind: 'contract',
      path: '',
      code: 'changed',
      message: '',
      ...entry
    });
  }

  function breaking(code, message, path, details, kind = 'contract') {
    addChange({ severity: 'breaking', kind, code, message, path, details });
  }

  function nonBreaking(code, message, path, details, kind = 'contract') {
    addChange({ severity: 'non-breaking', kind, code, message, path, details });
  }

  function noteUnsupported(code, message, path, details) {
    const entry = { code, message, path, details };
    unsupported.push(entry);
    addChange({ severity: 'unknown', kind: 'schema', code, message, path, details });
  }

  if (!isPlainObject(oldSpec) || !isPlainObject(newSpec)) {
    errors.push({ code: 'malformed-openapi', message: 'Both inputs must be OpenAPI documents represented as objects' });
    return finish();
  }
  for (const [label, spec] of [['old', oldSpec], ['new', newSpec]]) {
    if (typeof spec.openapi !== 'string' || !spec.openapi.startsWith('3.')) {
      errors.push({ code: 'unsupported-openapi-version', message: `${label} document does not declare an OpenAPI 3.x version`, version: spec.openapi });
    }
    if (!isPlainObject(spec.paths)) {
      errors.push({ code: 'malformed-openapi', message: `${label} document must contain a paths object` });
    }
  }
  if (errors.length) return finish();

  function resolveSchema(schema, root, location) {
    if (!isPlainObject(schema) || typeof schema.$ref !== 'string') return { schema, pointer: location };
    const resolved = dereference(schema, root, { pointer: location, maxDepth: maxDepth });
    if (resolved.error) return { error: resolved.error, message: resolved.message, ref: schema.$ref, pointer: location };
    return { schema: resolved.schema, pointer: resolved.pointer, chain: resolved.chain };
  }

  function compareValuesByMode(before, after, label, schemaPath, mode, direction) {
    if (deepEqual(before, after)) return;
    let isBreaking;
    let transition;
    if (before === undefined && after !== undefined) {
      // Adding a constraint narrows accepted input, but strengthens an output guarantee.
      isBreaking = mode === 'input';
      transition = 'added';
    } else if (before !== undefined && after === undefined) {
      // Removing a constraint widens accepted input, but weakens an output guarantee.
      isBreaking = mode === 'output';
      transition = 'removed';
    } else if (direction === 'lower-bound') {
      isBreaking = mode === 'input' ? after > before : after < before;
      transition = 'changed';
    } else if (direction === 'upper-bound') {
      isBreaking = mode === 'input' ? after < before : after > before;
      transition = 'changed';
    } else {
      isBreaking = true;
      transition = 'changed';
    }
    addChange({
      severity: isBreaking ? 'breaking' : 'non-breaking',
      kind: 'schema',
      code: `${label}-${transition}`,
      path: schemaPath,
      message: `${label} ${transition} (${JSON.stringify(before)} → ${JSON.stringify(after)})`,
      details: { before, after, mode }
    });
  }

  function compareSchema(beforeInput, afterInput, schemaPath, mode, context, depth = 0) {
    if (depth > maxDepth) {
      noteUnsupported('schema-depth-exceeded', `Schema comparison stopped at depth ${maxDepth}`, schemaPath);
      return;
    }

    const beforeResolved = resolveSchema(beforeInput, context.oldRoot, schemaPath);
    if (beforeResolved.error) {
      noteUnsupported(beforeResolved.error, `Old schema reference could not be resolved: ${beforeResolved.message}`, schemaPath, { ref: beforeResolved.ref });
      return;
    }
    const afterResolved = resolveSchema(afterInput, context.newRoot, schemaPath);
    if (afterResolved.error) {
      noteUnsupported(afterResolved.error, `New schema reference could not be resolved: ${afterResolved.message}`, schemaPath, { ref: afterResolved.ref });
      return;
    }

    const before = beforeResolved.schema;
    const after = afterResolved.schema;
    if (deepEqual(before, after)) return;

    if (typeof before === 'boolean' || typeof after === 'boolean') {
      const isBreaking = mode === 'input' ? after === false : before === false && after !== false;
      addChange({
        severity: isBreaking ? 'breaking' : 'non-breaking',
        kind: 'schema',
        code: 'boolean-schema-changed',
        path: schemaPath,
        message: `Boolean schema changed from ${JSON.stringify(before)} to ${JSON.stringify(after)}`,
        details: { before, after, mode }
      });
      return;
    }
    if (!isPlainObject(before) || !isPlainObject(after)) {
      noteUnsupported('malformed-schema', 'A schema was not an object or boolean and could not be compared', schemaPath, { before, after });
      return;
    }

    const pair = `${schemaIds.get(before)}→${schemaIds.get(after)}:${mode}`;
    if (context.visited.has(pair)) {
      noteUnsupported('cyclic-schema-comparison', 'Recursive schemas were encountered; comparison stopped at the repeated schema pair to remain safe', schemaPath);
      return;
    }
    context.visited.add(pair);
    try {
      const beforeTypes = schemaTypes(before);
      const afterTypes = schemaTypes(after);
      if (beforeTypes.length && afterTypes.length) {
        const removedTypes = beforeTypes.filter((type) => !afterTypes.includes(type) && !(type === 'number' && afterTypes.includes('integer')));
        const addedTypes = afterTypes.filter((type) => !beforeTypes.includes(type) && !(type === 'integer' && beforeTypes.includes('number')));
        const overlap = beforeTypes.some((type) => afterTypes.includes(type) || (type === 'integer' && afterTypes.includes('number')) || (type === 'number' && afterTypes.includes('integer')));
        if (!overlap) {
          breaking('schema-type-incompatible', `Schema type changed from ${beforeTypes.join('|')} to incompatible ${afterTypes.join('|')}`, schemaPath, { before: beforeTypes, after: afterTypes, mode });
        } else {
          if (mode === 'input' && removedTypes.length) {
            breaking('schema-type-narrowed', `Input schema no longer accepts type(s): ${removedTypes.join(', ')}`, schemaPath, { removedTypes, before: beforeTypes, after: afterTypes, mode });
          }
          if (mode === 'output' && addedTypes.length) {
            breaking('schema-type-expanded', `Response schema may now produce type(s) not previously documented: ${addedTypes.join(', ')}`, schemaPath, { addedTypes, before: beforeTypes, after: afterTypes, mode });
          }
          const compatibleTypes = mode === 'input' ? addedTypes : removedTypes;
          if (compatibleTypes.length) {
            nonBreaking('schema-type-compatible-change', `Schema type set changed compatibly (${beforeTypes.join('|')} → ${afterTypes.join('|')})`, schemaPath, { before: beforeTypes, after: afterTypes, mode });
          }
        }
      }

      if (before.format !== after.format && (before.format || after.format)) {
        breaking('schema-format-changed', `Schema format changed from ${JSON.stringify(before.format)} to ${JSON.stringify(after.format)}`, schemaPath, { before: before.format, after: after.format, mode });
      }

      if (before.pattern !== after.pattern && (before.pattern || after.pattern)) {
        noteUnsupported('pattern-comparison-limited', 'Regular expressions are never executed; exact implications of a pattern change cannot be determined', schemaPath, { before: before.pattern, after: after.pattern });
        breaking('schema-pattern-changed', 'Regular expression pattern changed; treated conservatively as breaking', schemaPath, { before: before.pattern, after: after.pattern, mode });
      }

      if (before.const !== after.const && (Object.prototype.hasOwnProperty.call(before, 'const') || Object.prototype.hasOwnProperty.call(after, 'const'))) {
        breaking('schema-const-changed', `Constant changed from ${JSON.stringify(before.const)} to ${JSON.stringify(after.const)}`, schemaPath, { before: before.const, after: after.const, mode });
      }

      if (Array.isArray(before.enum) || Array.isArray(after.enum)) {
        const beforeEnum = Array.isArray(before.enum) ? before.enum : [];
        const afterEnum = Array.isArray(after.enum) ? after.enum : [];
        const removedValues = beforeEnum.filter((item) => !afterEnum.some((candidate) => deepEqual(candidate, item)));
        const addedValues = afterEnum.filter((item) => !beforeEnum.some((candidate) => deepEqual(candidate, item)));
        if (mode === 'input' && removedValues.length) {
          breaking('schema-enum-values-removed', `Input enum values were removed: ${removedValues.map((v) => JSON.stringify(v)).join(', ')}`, schemaPath, { removedValues, addedValues, mode });
        } else if (mode === 'output' && addedValues.length) {
          breaking('schema-enum-values-added', `Response enum may now produce undocumented values: ${addedValues.map((v) => JSON.stringify(v)).join(', ')}`, schemaPath, { removedValues, addedValues, mode });
        } else if (removedValues.length || addedValues.length) {
          nonBreaking('schema-enum-compatible-change', 'Enum values changed in a direction compatible with this use', schemaPath, { removedValues, addedValues, mode });
        }
      }

      compareValuesByMode(before.minimum, after.minimum, 'minimum', schemaPath, mode, 'lower-bound');
      compareValuesByMode(before.maximum, after.maximum, 'maximum', schemaPath, mode, 'upper-bound');
      compareValuesByMode(before.exclusiveMinimum, after.exclusiveMinimum, 'exclusiveMinimum', schemaPath, mode, 'lower-bound');
      compareValuesByMode(before.exclusiveMaximum, after.exclusiveMaximum, 'exclusiveMaximum', schemaPath, mode, 'upper-bound');
      compareValuesByMode(before.minLength, after.minLength, 'minLength', schemaPath, mode, 'lower-bound');
      compareValuesByMode(before.maxLength, after.maxLength, 'maxLength', schemaPath, mode, 'upper-bound');
      compareValuesByMode(before.minItems, after.minItems, 'minItems', schemaPath, mode, 'lower-bound');
      compareValuesByMode(before.maxItems, after.maxItems, 'maxItems', schemaPath, mode, 'upper-bound');
      compareValuesByMode(before.minProperties, after.minProperties, 'minProperties', schemaPath, mode, 'lower-bound');
      compareValuesByMode(before.maxProperties, after.maxProperties, 'maxProperties', schemaPath, mode, 'upper-bound');

      if (before.multipleOf !== after.multipleOf && (before.multipleOf !== undefined || after.multipleOf !== undefined)) {
        noteUnsupported('multipleOf-comparison-limited', 'multipleOf implications are not mathematically decomposed; the change is conservatively marked breaking', schemaPath, { before: before.multipleOf, after: after.multipleOf });
        breaking('schema-multipleOf-changed', `multipleOf changed from ${JSON.stringify(before.multipleOf)} to ${JSON.stringify(after.multipleOf)}`, schemaPath, { before: before.multipleOf, after: after.multipleOf, mode });
      }

      const beforeRequired = new Set(Array.isArray(before.required) ? before.required : []);
      const afterRequired = new Set(Array.isArray(after.required) ? after.required : []);
      const newlyRequired = [...afterRequired].filter((key) => !beforeRequired.has(key));
      const noLongerRequired = [...beforeRequired].filter((key) => !afterRequired.has(key));
      if (mode === 'input' && newlyRequired.length) {
        breaking('schema-required-added', `New required propert${newlyRequired.length === 1 ? 'y' : 'ies'}: ${newlyRequired.join(', ')}`, schemaPath, { properties: newlyRequired, mode });
      }
      if (mode === 'output' && noLongerRequired.length) {
        breaking('schema-required-removed', `Response properties are no longer required: ${noLongerRequired.join(', ')}`, schemaPath, { properties: noLongerRequired, mode });
      }
      const compatibleRequired = mode === 'input' ? noLongerRequired : newlyRequired;
      if (compatibleRequired.length) {
        nonBreaking('schema-required-compatible-change', `Required property set changed compatibly: ${compatibleRequired.join(', ')}`, schemaPath, { properties: compatibleRequired, mode });
      }

      const beforeProps = isPlainObject(before.properties) ? before.properties : {};
      const afterProps = isPlainObject(after.properties) ? after.properties : {};
      for (const key of Object.keys(beforeProps)) {
        const childPath = `${schemaPath}.properties.${key}`;
        if (!(key in afterProps)) {
          const severity = mode === 'output' || beforeRequired.has(key) || mode === 'input' ? 'breaking' : 'non-breaking';
          addChange({
            severity,
            kind: 'schema',
            code: 'schema-property-removed',
            path: childPath,
            message: `Documented property ${JSON.stringify(key)} was removed`,
            details: { property: key, mode }
          });
        } else {
          compareSchema(beforeProps[key], afterProps[key], childPath, mode, context, depth + 1);
        }
      }
      for (const key of Object.keys(afterProps)) {
        if (!(key in beforeProps)) {
          const outputViolatesClosedSchema = mode === 'output' && before.additionalProperties === false;
          addChange({
            severity: outputViolatesClosedSchema ? 'breaking' : 'non-breaking',
            kind: 'schema',
            code: 'schema-property-added',
            path: `${schemaPath}.properties.${key}`,
            message: `Property ${JSON.stringify(key)} was added`,
            details: { property: key, mode }
          });
        }
      }

      if (before.additionalProperties !== after.additionalProperties && (before.additionalProperties !== undefined || after.additionalProperties !== undefined)) {
        const beforeOpen = before.additionalProperties !== false;
        const afterOpen = after.additionalProperties !== false;
        let isBreaking = false;
        if (mode === 'input') isBreaking = beforeOpen && !afterOpen;
        else isBreaking = !beforeOpen && afterOpen;
        addChange({
          severity: isBreaking ? 'breaking' : 'non-breaking',
          kind: 'schema',
          code: 'schema-additionalProperties-changed',
          path: schemaPath,
          message: `additionalProperties changed from ${JSON.stringify(before.additionalProperties)} to ${JSON.stringify(after.additionalProperties)}`,
          details: { before: before.additionalProperties, after: after.additionalProperties, mode }
        });
      }

      if (before.items !== undefined || after.items !== undefined) {
        if (before.items === undefined || after.items === undefined) {
          addChange({
            severity: 'breaking',
            kind: 'schema',
            code: 'schema-items-removed-or-added',
            path: `${schemaPath}.items`,
            message: 'Array item schema was added or removed',
            details: { before: before.items !== undefined, after: after.items !== undefined, mode }
          });
        } else {
          compareSchema(before.items, after.items, `${schemaPath}.items`, mode, context, depth + 1);
        }
      }

      for (const keyword of ['allOf', 'anyOf', 'oneOf']) {
        const beforeBranches = Array.isArray(before[keyword]) ? before[keyword] : [];
        const afterBranches = Array.isArray(after[keyword]) ? after[keyword] : [];
        if (!beforeBranches.length && !afterBranches.length) continue;
        noteUnsupported('composition-comparison-approximated', `${keyword} comparison is pairwise for equal branch counts and otherwise conservative; full schema implication is not implemented`, schemaPath, { beforeBranches: beforeBranches.length, afterBranches: afterBranches.length });
        if (beforeBranches.length !== afterBranches.length) {
          breaking(`schema-${keyword}-arity-changed`, `${keyword} branch count changed from ${beforeBranches.length} to ${afterBranches.length}; treated conservatively as breaking`, schemaPath, { before: beforeBranches.length, after: afterBranches.length, mode });
        } else {
          beforeBranches.forEach((branch, index) => compareSchema(branch, afterBranches[index], `${schemaPath}.${keyword}[${index}]`, mode, context, depth + 1));
        }
      }

      for (const keyword of ['not', 'if', 'then', 'else', 'dependentSchemas', 'unevaluatedProperties', 'unevaluatedItems', 'discriminator']) {
        if (before[keyword] !== undefined || after[keyword] !== undefined) {
          noteUnsupported('schema-keyword-comparison-unsupported', `${keyword} comparison is not supported and was not semantically evaluated`, schemaPath, { keyword });
        }
      }
    } finally {
      context.visited.delete(pair);
    }
  }

  function mergeParameters(pathItem, operation) {
    const merged = new Map();
    const add = (parameter) => {
      if (!isPlainObject(parameter)) return;
      const name = parameter.name;
      const location = parameter.in;
      if (typeof name !== 'string' || typeof location !== 'string') return;
      merged.set(`${location}:${name}`, parameter);
    };
    (Array.isArray(pathItem.parameters) ? pathItem.parameters : []).forEach(add);
    (Array.isArray(operation.parameters) ? operation.parameters : []).forEach(add);
    return merged;
  }

  function parameterIdentity(parameter) {
    return `${parameter.in || 'query'} parameter ${JSON.stringify(parameter.name || '<unnamed>')}`;
  }

  function compareParameter(before, after, operationPath, context) {
    const label = parameterIdentity(before);
    if ((before.required === true) !== (after.required === true)) {
      if (after.required === true) {
        breaking('parameter-became-required', `${label} became required`, operationPath, { before: before.required === true, after: after.required === true }, 'request');
      } else {
        nonBreaking('parameter-became-optional', `${label} became optional`, operationPath, { before: before.required === true, after: after.required === true }, 'request');
      }
    }
    if (before.in !== after.in || before.name !== after.name) {
      breaking('parameter-identity-changed', `Parameter identity changed from ${label} to ${parameterIdentity(after)}`, operationPath, { before: { name: before.name, in: before.in }, after: { name: after.name, in: after.in } }, 'request');
    }
    if (before.schema !== undefined && after.schema !== undefined) {
      compareSchema(before.schema, after.schema, `${operationPath}.parameters[${before.in}.${before.name}].schema`, 'input', context);
    } else if (before.schema !== after.schema) {
      breaking('parameter-schema-removed-or-added', `Schema for ${label} was added or removed`, operationPath, { before: before.schema !== undefined, after: after.schema !== undefined }, 'request');
    }
    for (const keyword of ['style', 'explode', 'allowEmptyValue', 'allowReserved']) {
      if (!deepEqual(before[keyword], after[keyword])) {
        noteUnsupported('parameter-serialization-comparison-limited', `Parameter serialization keyword ${keyword} changed; runtime serialization implications are not fully modeled`, operationPath, { keyword, before: before[keyword], after: after[keyword] });
      }
    }
  }

  function compareMediaTypes(beforeContent, afterContent, operationPath, mode, context) {
    const beforeObject = isPlainObject(beforeContent) ? beforeContent : {};
    const afterObject = isPlainObject(afterContent) ? afterContent : {};
    for (const mediaType of Object.keys(beforeObject)) {
      const mediaPath = `${operationPath}.${mode === 'input' ? 'requestBody' : 'responses'}.content[${mediaType}]`;
      if (!(mediaType in afterObject)) {
        breaking('media-type-removed', `Media type ${mediaType} was removed`, mediaPath, { mediaType, mode }, mode === 'input' ? 'request' : 'response');
        continue;
      }
      const beforeSchema = beforeObject[mediaType] && beforeObject[mediaType].schema;
      const afterSchema = afterObject[mediaType] && afterObject[mediaType].schema;
      if (beforeSchema !== undefined && afterSchema !== undefined) {
        compareSchema(beforeSchema, afterSchema, `${mediaPath}.schema`, mode, context);
      } else if (beforeSchema !== afterSchema) {
        breaking('media-schema-removed-or-added', `Schema for media type ${mediaType} was added or removed`, mediaPath, { before: beforeSchema !== undefined, after: afterSchema !== undefined, mode }, mode === 'input' ? 'request' : 'response');
      }
    }
    for (const mediaType of Object.keys(afterObject)) {
      if (!(mediaType in beforeObject)) {
        nonBreaking('media-type-added', `Media type ${mediaType} was added`, `${operationPath}.content[${mediaType}]`, { mediaType, mode }, mode === 'input' ? 'request' : 'response');
      }
    }
  }

  function compareOperations(pathName, method, beforeOperation, afterOperation, context) {
    const operationPath = `${method.toUpperCase()} ${pathName}`;
    if ((beforeOperation.deprecated === true) !== (afterOperation.deprecated === true)) {
      addChange({
        severity: afterOperation.deprecated === true ? 'breaking' : 'non-breaking',
        kind: 'operation',
        code: afterOperation.deprecated === true ? 'operation-deprecated' : 'operation-undeprecated',
        path: operationPath,
        message: afterOperation.deprecated === true ? 'Operation became deprecated' : 'Operation is no longer deprecated'
      });
    }

    const beforeParameters = mergeParameters(context.beforePathItem, beforeOperation);
    const afterParameters = mergeParameters(context.afterPathItem, afterOperation);
    for (const [key, beforeParameter] of beforeParameters) {
      if (!afterParameters.has(key)) {
        breaking('parameter-removed', `${parameterIdentity(beforeParameter)} was removed`, operationPath, { parameter: { name: beforeParameter.name, in: beforeParameter.in } }, 'request');
      } else {
        compareParameter(beforeParameter, afterParameters.get(key), operationPath, context);
      }
    }
    for (const [key, afterParameter] of afterParameters) {
      if (!beforeParameters.has(key)) {
        if (afterParameter.required === true) {
          breaking('required-parameter-added', `${parameterIdentity(afterParameter)} was added as required`, operationPath, { parameter: { name: afterParameter.name, in: afterParameter.in } }, 'request');
        } else {
          nonBreaking('optional-parameter-added', `${parameterIdentity(afterParameter)} was added as optional`, operationPath, { parameter: { name: afterParameter.name, in: afterParameter.in } }, 'request');
        }
      }
    }

    const beforeBody = isPlainObject(beforeOperation.requestBody) ? beforeOperation.requestBody : undefined;
    const afterBody = isPlainObject(afterOperation.requestBody) ? afterOperation.requestBody : undefined;
    if (!beforeBody && afterBody) {
      if (afterBody.required === true) breaking('required-request-body-added', 'A required request body was added', operationPath, undefined, 'request');
      else nonBreaking('optional-request-body-added', 'An optional request body was added', operationPath, undefined, 'request');
    } else if (beforeBody && !afterBody) {
      breaking('request-body-removed', 'The documented request body was removed', operationPath, undefined, 'request');
    } else if (beforeBody && afterBody) {
      if ((beforeBody.required === true) !== (afterBody.required === true)) {
        if (afterBody.required === true) breaking('request-body-became-required', 'Request body became required', operationPath, undefined, 'request');
        else nonBreaking('request-body-became-optional', 'Request body became optional', operationPath, undefined, 'request');
      }
      compareMediaTypes(beforeBody.content, afterBody.content, operationPath, 'input', context);
    }

    const beforeResponses = isPlainObject(beforeOperation.responses) ? beforeOperation.responses : {};
    const afterResponses = isPlainObject(afterOperation.responses) ? afterOperation.responses : {};
    for (const status of Object.keys(beforeResponses)) {
      const responsePath = `${operationPath}.responses[${status}]`;
      if (!(status in afterResponses)) {
        breaking('response-removed', `Response ${status} was removed`, responsePath, { status }, 'response');
        continue;
      }
      compareMediaTypes(beforeResponses[status] && beforeResponses[status].content, afterResponses[status] && afterResponses[status].content, `${responsePath}`, 'output', context);
    }
    for (const status of Object.keys(afterResponses)) {
      if (!(status in beforeResponses)) {
        nonBreaking('response-added', `Response ${status} was added`, `${operationPath}.responses[${status}]`, { status }, 'response');
      }
    }
  }

  const beforePaths = oldSpec.paths;
  const afterPaths = newSpec.paths;
  const beforeByCanonical = new Map();
  const afterByCanonical = new Map();
  for (const [pathName, pathItem] of Object.entries(beforePaths)) {
    if (!beforeByCanonical.has(canonicalPath(pathName))) beforeByCanonical.set(canonicalPath(pathName), { pathName, pathItem });
  }
  for (const [pathName, pathItem] of Object.entries(afterPaths)) {
    if (!afterByCanonical.has(canonicalPath(pathName))) afterByCanonical.set(canonicalPath(pathName), { pathName, pathItem });
  }

  for (const [key, beforeEntry] of beforeByCanonical) {
    const afterEntry = afterByCanonical.get(key);
    if (!afterEntry || !isPlainObject(afterEntry.pathItem)) {
      breaking('path-removed', `Path ${beforeEntry.pathName} was removed`, beforeEntry.pathName, { path: beforeEntry.pathName }, 'operation');
      continue;
    }
    if (beforeEntry.pathName !== afterEntry.pathName) {
      nonBreaking('path-template-parameter-renamed', `Path template changed from ${beforeEntry.pathName} to ${afterEntry.pathName}; paths were still matched structurally`, beforeEntry.pathName, { before: beforeEntry.pathName, after: afterEntry.pathName }, 'operation');
    }
    if (!isPlainObject(beforeEntry.pathItem)) continue;
    for (const method of METHODS) {
      const beforeOperation = beforeEntry.pathItem[method];
      const afterOperation = afterEntry.pathItem[method];
      if (isPlainObject(beforeOperation) && !isPlainObject(afterOperation)) {
        breaking('operation-removed', `${method.toUpperCase()} ${beforeEntry.pathName} was removed`, `${method.toUpperCase()} ${beforeEntry.pathName}`, { method, path: beforeEntry.pathName }, 'operation');
      } else if (!isPlainObject(beforeOperation) && isPlainObject(afterOperation)) {
        nonBreaking('operation-added', `${method.toUpperCase()} ${afterEntry.pathName} was added`, `${method.toUpperCase()} ${afterEntry.pathName}`, { method, path: afterEntry.pathName }, 'operation');
      } else if (isPlainObject(beforeOperation) && isPlainObject(afterOperation)) {
        compareOperations(beforeEntry.pathName, method, beforeOperation, afterOperation, {
          beforePathItem: beforeEntry.pathItem,
          afterPathItem: afterEntry.pathItem,
          oldRoot: oldSpec,
          newRoot: newSpec,
          visited: new Set()
        });
      }
    }
  }
  for (const [key, afterEntry] of afterByCanonical) {
    if (!beforeByCanonical.has(key)) {
      nonBreaking('path-added', `Path ${afterEntry.pathName} was added`, afterEntry.pathName, { path: afterEntry.pathName }, 'operation');
    }
  }

  return finish();

  function finish() {
    const breakingChanges = changes.filter((change) => change.severity === 'breaking');
    const nonBreakingChanges = changes.filter((change) => change.severity === 'non-breaking');
    return {
      compatible: breakingChanges.length === 0 && errors.length === 0,
      summary: {
        breaking: breakingChanges.length,
        nonBreaking: nonBreakingChanges.length,
        unknown: changes.filter((change) => change.severity === 'unknown').length,
        total: changes.length,
        errors: errors.length
      },
      breakingChanges,
      nonBreakingChanges,
      changes,
      unsupported,
      errors
    };
  }
}

module.exports = {
  compareOpenApiContracts,
  diffOpenApiContracts: compareOpenApiContracts,
  compareOpenApi: compareOpenApiContracts
};

return module.exports;})();
modules.infer=(()=>{const module={};
'use strict';

const { isPlainObject, stableStringify, deepClone } = modules.schemaUtils;

function scalarType(value) {
  if (value === null) return 'null';
  if (Array.isArray(value)) return 'array';
  if (typeof value === 'number') return Number.isInteger(value) ? 'integer' : 'number';
  return typeof value;
}

function makeScalar(type) {
  return { kind: 'scalar', type, count: 1 };
}

function inferNode(value, warnings, path, seen, depth, maxDepth) {
  if (depth > maxDepth) {
    warnings.push({ code: 'max-depth-exceeded', message: `Inference stopped at ${path} because the depth limit was reached`, path });
    return makeScalar('unknown');
  }
  if (value === undefined) {
    warnings.push({ code: 'undefined-omitted', message: `undefined at ${path} is not representable in JSON and was omitted`, path });
    return null;
  }
  if (typeof value === 'number' && !Number.isFinite(value)) {
    warnings.push({ code: 'non-finite-number', message: `Non-finite number at ${path} is not representable in JSON; treated as null`, path });
    return makeScalar('null');
  }
  if (typeof value === 'function' || typeof value === 'symbol' || typeof value === 'bigint') {
    warnings.push({ code: 'unsupported-value', message: `${typeof value} at ${path} is not representable in JSON and was omitted`, path });
    return null;
  }
  if (value && typeof value === 'object') {
    if (seen.has(value)) {
      warnings.push({ code: 'cyclic-instance', message: `Cycle at ${path} is not representable in JSON; the repeated value was omitted`, path });
      return null;
    }
    seen.add(value);
    try {
      if (Array.isArray(value)) {
        const items = [];
        value.forEach((item, index) => {
          const child = inferNode(item, warnings, `${path}[${index}]`, seen, depth + 1, maxDepth);
          if (child) items.push(child);
        });
        return { kind: 'array', count: 1, items };
      }
      if (!isPlainObject(value)) {
        warnings.push({ code: 'non-json-object', message: `Non-plain object at ${path} was treated as a string`, path });
        return makeScalar('string');
      }
      const properties = new Map();
      for (const [key, childValue] of Object.entries(value)) {
        const child = inferNode(childValue, warnings, `${path}.${key}`, seen, depth + 1, maxDepth);
        if (child) {
          if (!properties.has(key)) properties.set(key, []);
          properties.get(key).push(child);
        }
      }
      return { kind: 'object', count: 1, properties };
    } finally {
      seen.delete(value);
    }
  }
  return makeScalar(scalarType(value));
}

function cloneNode(node) {
  if (node.kind === 'scalar') return { ...node };
  if (node.kind === 'array') return { kind: 'array', count: node.count, items: node.items.map(cloneNode) };
  if (node.kind === 'object') {
    const properties = new Map();
    for (const [key, children] of node.properties) properties.set(key, children.map(cloneNode));
    return { kind: 'object', count: node.count, properties };
  }
  return { kind: 'union', count: node.count, branches: node.branches.map(cloneNode) };
}

function compatibleScalar(left, right) {
  return left.type === right.type ||
    (left.type === 'integer' && right.type === 'number') ||
    (left.type === 'number' && right.type === 'integer');
}

function mergeNodes(left, right) {
  if (!left) return cloneNode(right);
  if (!right) return cloneNode(left);

  if (left.kind === 'scalar' && right.kind === 'scalar' && compatibleScalar(left, right)) {
    return { kind: 'scalar', type: left.type === 'number' || right.type === 'number' ? 'number' : left.type, count: left.count + right.count };
  }
  if (left.kind === 'array' && right.kind === 'array') {
    return {
      kind: 'array',
      count: left.count + right.count,
      items: mergeMany([...left.items, ...right.items])
    };
  }
  if (left.kind === 'object' && right.kind === 'object') {
    const properties = new Map();
    for (const key of new Set([...left.properties.keys(), ...right.properties.keys()])) {
      properties.set(key, [...(left.properties.get(key) || []).map(cloneNode), ...(right.properties.get(key) || []).map(cloneNode)]);
    }
    return { kind: 'object', count: left.count + right.count, properties };
  }

  const branches = [];
  const flatten = (node) => {
    if (node.kind === 'union') node.branches.forEach(flatten);
    else branches.push(cloneNode(node));
  };
  flatten(left);
  flatten(right);
  return { kind: 'union', count: left.count + right.count, branches: mergeUnionBranches(branches) };
}

function mergeUnionBranches(branches) {
  const merged = [];
  for (const branch of branches) {
    let targetIndex = -1;
    for (let index = 0; index < merged.length; index += 1) {
      const candidate = merged[index];
      if (candidate.kind === branch.kind && (candidate.kind !== 'scalar' || compatibleScalar(candidate, branch))) {
        targetIndex = index;
        break;
      }
    }
    if (targetIndex === -1) merged.push(cloneNode(branch));
    else merged[targetIndex] = mergeNodes(merged[targetIndex], branch);
  }
  return merged;
}

function mergeMany(nodes) {
  if (!nodes.length) return [];
  const [first, ...rest] = nodes;
  let merged = cloneNode(first);
  const out = [];
  // Children inside arrays are not independent alternatives merely because they appear in
  // separate positions; folding them pairwise preserves shared object/array structure.
  for (const node of rest) merged = mergeNodes(merged, node);
  out.push(merged);
  return out;
}

function scalarSchema(type) {
  if (type === 'unknown') return {};
  return { type };
}

function nodeToSchema(node) {
  if (node.kind === 'scalar') return scalarSchema(node.type);
  if (node.kind === 'array') {
    const schema = { type: 'array' };
    if (node.items.length) {
      let mergedItems = node.items[0];
      for (const item of node.items.slice(1)) mergedItems = mergeNodes(mergedItems, item);
      const itemSchema = nodeToSchema(mergedItems);
      if (Object.keys(itemSchema).length) schema.items = itemSchema;
    }
    return schema;
  }
  if (node.kind === 'object') {
    const schema = { type: 'object', properties: {} };
    const required = [];
    for (const [key, children] of [...node.properties.entries()].sort(([a], [b]) => a.localeCompare(b))) {
      const mergedChildren = mergeMany(children);
      const childNode = mergedChildren[0];
      schema.properties[key] = nodeToSchema(childNode);
      const occurrences = children.reduce((sum, child) => sum + child.count, 0);
      if (occurrences >= node.count) required.push(key);
    }
    if (!Object.keys(schema.properties).length) delete schema.properties;
    if (required.length) schema.required = required;
    return schema;
  }
  if (node.kind === 'union') {
    const branches = mergeUnionBranches(node.branches).map(nodeToSchema);
    const unique = [];
    const seen = new Set();
    for (const branch of branches) {
      const key = stableStringify(branch);
      if (!seen.has(key)) {
        seen.add(key);
        unique.push(branch);
      }
    }
    if (unique.length === 1) return unique[0];
    return { anyOf: unique };
  }
  return {};
}

function collectObjectSchemas(schema, path, occurrences) {
  if (!isPlainObject(schema)) return;
  if (schema.type === 'object' && schema.properties) {
    const key = stableStringify(schema);
    if (!occurrences.has(key)) occurrences.set(key, []);
    occurrences.get(key).push({ schema, path });
  }
  for (const [key, value] of Object.entries(schema)) {
    if (key === 'properties' && isPlainObject(value)) {
      for (const [childKey, child] of Object.entries(value)) collectObjectSchemas(child, `${path}/properties/${childKey}`, occurrences);
    } else if (Array.isArray(value)) {
      value.forEach((child, index) => { if (isPlainObject(child)) collectObjectSchemas(child, `${path}/${key}/${index}`, occurrences); });
    } else if (isPlainObject(value)) {
      collectObjectSchemas(value, `${path}/${key}`, occurrences);
    }
  }
}

function replaceSchemaObject(root, target, replacement, state) {
  if (!root || typeof root !== 'object') return root;
  if (root === target) return replacement;
  if (state.has(root)) return root;
  state.add(root);
  for (const [key, value] of Object.entries(root)) {
    if (value === target) root[key] = replacement;
    else if (Array.isArray(value)) value.forEach((child, index) => { if (child === target) value[index] = replacement; else replaceSchemaObject(child, target, replacement, state); });
    else if (value && typeof value === 'object') replaceSchemaObject(value, target, replacement, state);
  }
  return root;
}

function applyReusableDefinitions(schema) {
  const output = deepClone(schema);
  const occurrences = new Map();
  collectObjectSchemas(output, '#', occurrences);
  const repeated = [...occurrences.entries()].filter(([, hits]) => hits.length > 1);
  if (!repeated.length) return output;
  output.$defs = output.$defs || {};
  repeated.forEach(([, hits], index) => {
    // Do not factor out the root; a root $ref would make every consumer resolve one extra hop.
    const reusableHits = hits.filter((hit) => hit.path !== '#');
    if (!reusableHits.length) return;
    const name = `ReusableObject${index + 1}`;
    output.$defs[name] = deepClone(reusableHits[0].schema);
    for (const hit of reusableHits) {
      const targetKeys = Object.keys(hit.schema);
      for (const key of targetKeys) delete hit.schema[key];
      Object.assign(hit.schema, { $ref: `#/$defs/${name}` });
    }
  });
  return output;
}

function inferJsonSchemaDetailed(payloads, options = {}) {
  const samples = Array.isArray(payloads) ? payloads : [payloads];
  const warnings = [];
  const maxDepth = options.maxDepth ?? 100;
  const nodes = [];
  samples.forEach((sample, index) => {
    const node = inferNode(sample, warnings, `$${samples.length > 1 ? `[${index}]` : ''}`, new Set(), 0, maxDepth);
    if (node) nodes.push(node);
  });

  let schema = {};
  if (!nodes.length) {
    warnings.push({ code: 'no-usable-payloads', message: 'No JSON-representable payloads were supplied; the unconstrained schema {} was returned', path: '$' });
  } else {
    let merged = nodes[0];
    for (const node of nodes.slice(1)) merged = mergeNodes(merged, node);
    schema = nodeToSchema(merged);
  }

  if (options.reuse === true) schema = applyReusableDefinitions(schema);
  if (options.includeWarnings !== false && warnings.length) schema['x-inference-warnings'] = warnings.map(({ code, message, path }) => ({ code, message, path }));
  return { schema, warnings };
}

function inferJsonSchema(payloads, options = {}) {
  const detailed = inferJsonSchemaDetailed(payloads, options);
  return options.detailed ? detailed : detailed.schema;
}

module.exports = {
  inferJsonSchema,
  inferSchema: inferJsonSchema,
  inferJsonSchemaDetailed
};

return module.exports;})();
modules.clientGenerator=(()=>{const module={};
'use strict';

const { isPlainObject, dereference } = modules.schemaUtils;

const METHODS = ['get', 'put', 'post', 'delete', 'options', 'head', 'patch', 'trace'];

function words(input) {
  return String(input)
    .replace(/([a-z0-9])([A-Z])/g, '$1 $2')
    .split(/[^A-Za-z0-9]+/)
    .filter(Boolean);
}

function pascalCase(input, fallback = 'Generated') {
  const parts = words(input);
  if (!parts.length) return fallback;
  const value = parts.map((part) => part.charAt(0).toUpperCase() + part.slice(1)).join('');
  return /^[A-Za-z_]/.test(value) ? value : `${fallback}${value}`;
}

function camelCase(input, fallback = 'operation') {
  const pascal = pascalCase(input, fallback);
  return pascal.charAt(0).toLowerCase() + pascal.slice(1);
}

function propertyName(name) {
  return /^[A-Za-z_$][A-Za-z0-9_$]*$/.test(name) ? name : JSON.stringify(name);
}

function literal(value) {
  if (typeof value === 'string') return JSON.stringify(value);
  if (value === null) return 'null';
  if (['number', 'boolean'].includes(typeof value)) return JSON.stringify(value);
  return 'unknown';
}

function generateTypeScriptClientDetailed(spec, options = {}) {
  const warnings = [];
  const errors = [];
  if (!isPlainObject(spec)) {
    errors.push({ code: 'malformed-openapi', message: 'OpenAPI input must be an object' });
    return { code: '', warnings, errors, operations: [] };
  }
  if (typeof spec.openapi !== 'string' || !spec.openapi.startsWith('3.')) {
    errors.push({ code: 'unsupported-openapi-version', message: 'Only OpenAPI 3.x JSON documents are supported', version: spec.openapi });
  }
  if (!isPlainObject(spec.paths)) errors.push({ code: 'malformed-openapi', message: 'OpenAPI document must contain a paths object' });
  if (errors.length) return { code: '', warnings, errors, operations: [] };

  const schemas = isPlainObject(spec.components) && isPlainObject(spec.components.schemas) ? spec.components.schemas : {};
  const componentNames = new Map();
  const usedNames = new Set();
  for (const rawName of Object.keys(schemas)) {
    let name = pascalCase(rawName, 'Schema');
    let suffix = 2;
    while (usedNames.has(name)) name = `${pascalCase(rawName, 'Schema')}${suffix++}`;
    usedNames.add(name);
    componentNames.set(rawName, name);
  }

  function warn(code, message, details) {
    warnings.push({ code, message, details });
  }

  function resolveReference(value, expectedLocation = '') {
    if (!isPlainObject(value) || typeof value.$ref !== 'string') return { value };
    const resolved = dereference(value, spec, { pointer: expectedLocation || '#' });
    if (resolved.error) {
      warn(resolved.error, `Reference ${value.$ref} could not be resolved: ${resolved.message}`, { ref: value.$ref });
      return { value: undefined };
    }
    return { value: resolved.schema, pointer: resolved.pointer };
  }

  const objectStack = new WeakSet();

  function schemaToType(schema, context = '', stack = []) {
    if (typeof schema === 'boolean') return schema ? 'unknown' : 'never';
    if (!isPlainObject(schema)) return 'unknown';

    if (typeof schema.$ref === 'string') {
      const ref = schema.$ref;
      const match = ref.match(/^#\/components\/schemas\/([^/]+)$/);
      if (match) {
        const rawName = match[1].replace(/~1/g, '/').replace(/~0/g, '~');
        return componentNames.get(rawName) || 'unknown';
      }
      const resolved = resolveReference(schema, context);
      if (!resolved.value) {
        warn('unresolved-ref-type', `Reference ${ref} could not be represented; using unknown`, { ref, context });
        return 'unknown';
      }
      if (stack.includes(resolved.value)) {
        warn('cyclic-inline-schema', `Recursive inline schema at ${context} was approximated as unknown`, { context });
        return 'unknown';
      }
      return schemaToType(resolved.value, context, [...stack, resolved.value]);
    }

    if (objectStack.has(schema)) {
      warn('cyclic-schema-object', `Cyclic schema object at ${context} was approximated as unknown`, { context });
      return 'unknown';
    }
    objectStack.add(schema);
    try {
      if (Object.prototype.hasOwnProperty.call(schema, 'const')) return literal(schema.const);
      if (Array.isArray(schema.enum) && schema.enum.length) {
        return schema.enum.map(literal).join(' | ') || 'never';
      }
      if (Array.isArray(schema.oneOf) && schema.oneOf.length) {
        return schema.oneOf.map((branch, index) => schemaToType(branch, `${context}.oneOf[${index}]`, stack)).join(' | ');
      }
      if (Array.isArray(schema.anyOf) && schema.anyOf.length) {
        return schema.anyOf.map((branch, index) => schemaToType(branch, `${context}.anyOf[${index}]`, stack)).join(' | ');
      }
      if (Array.isArray(schema.allOf) && schema.allOf.length) {
        return schema.allOf.map((branch, index) => `(${schemaToType(branch, `${context}.allOf[${index}]`, stack)})`).join(' & ');
      }
      if (schema.not !== undefined || schema.if !== undefined || schema.then !== undefined || schema.else !== undefined) {
        warn('conditional-schema-approximated', `Conditional or negated schema at ${context} cannot be represented exactly in TypeScript; using unknown`, { context });
        return 'unknown';
      }

      let types = [];
      if (typeof schema.type === 'string') types = [schema.type];
      else if (Array.isArray(schema.type)) types = schema.type.filter((type) => typeof type === 'string');
      else if (schema.properties || schema.required || schema.additionalProperties) types = ['object'];
      else if (schema.items || schema.prefixItems) types = ['array'];
      else if (schema.minimum !== undefined || schema.maximum !== undefined || schema.multipleOf !== undefined) types = ['number'];
      else if (schema.minLength !== undefined || schema.maxLength !== undefined || schema.pattern !== undefined) types = ['string'];

      if (!types.length) return 'unknown';
      const rendered = types.map((type) => {
        if (type === 'string') return 'string';
        if (type === 'number' || type === 'integer') return 'number';
        if (type === 'boolean') return 'boolean';
        if (type === 'null') return 'null';
        if (type === 'array') {
          if (Array.isArray(schema.prefixItems)) {
            const tuple = schema.prefixItems.map((item, index) => schemaToType(item, `${context}.prefixItems[${index}]`, stack));
            if (schema.items === false) return `[${tuple.join(', ')}]`;
            if (schema.items !== undefined) return `[${[...tuple, `...${schemaToType(schema.items, `${context}.items`, stack)}[]`].join(', ')}]`;
            return `[${tuple.join(', ')}]`;
          }
          if (Array.isArray(schema.items)) {
            warn('tuple-items-array-form', `Legacy tuple array form at ${context} was converted to a tuple`, { context });
            return `[${schema.items.map((item, index) => schemaToType(item, `${context}.items[${index}]`, stack)).join(', ')}]`;
          }
          const itemType = schema.items === undefined ? 'unknown' : schemaToType(schema.items, `${context}.items`, stack);
          return `Array<${itemType}>`;
        }
        if (type === 'object') {
          const properties = isPlainObject(schema.properties) ? schema.properties : {};
          const required = new Set(Array.isArray(schema.required) ? schema.required : []);
          const lines = [];
          for (const [key, propertySchema] of Object.entries(properties)) {
            const optional = required.has(key) ? '' : '?';
            lines.push(`  ${propertyName(key)}${optional}: ${schemaToType(propertySchema, `${context}.properties.${key}`, stack)};`);
          }
          if (schema.additionalProperties && isPlainObject(schema.additionalProperties)) {
            lines.push(`  [key: string]: ${schemaToType(schema.additionalProperties, `${context}.additionalProperties`, stack)};`);
          } else if (schema.additionalProperties !== false && !lines.length) {
            return 'Record<string, unknown>';
          }
          return `{\n${lines.join('\n')}\n}`;
        }
        warn('unsupported-schema-type', `Schema type ${type} at ${context} is not representable; using unknown`, { type, context });
        return 'unknown';
      });
      if (schema.nullable === true) rendered.push('null');
      return [...new Set(rendered)].join(' | ');
    } finally {
      objectStack.delete(schema);
    }
  }

  const typeSections = [];
  for (const [rawName, schema] of Object.entries(schemas)) {
    const name = componentNames.get(rawName);
    const type = schemaToType(schema, `#/components/schemas/${rawName}`);
    typeSections.push(`export type ${name} = ${type};`);
  }

  function mergeParameters(pathItem, operation) {
    const merged = new Map();
    const add = (parameter) => {
      const resolved = resolveReference(parameter, 'parameter');
      const item = resolved.value;
      if (!isPlainObject(item) || typeof item.name !== 'string' || typeof item.in !== 'string') return;
      merged.set(`${item.in}:${item.name}`, item);
    };
    (Array.isArray(pathItem.parameters) ? pathItem.parameters : []).forEach(add);
    (Array.isArray(operation.parameters) ? operation.parameters : []).forEach(add);
    return [...merged.values()];
  }

  function preferredContent(content) {
    if (!isPlainObject(content)) return undefined;
    const keys = Object.keys(content);
    if (!keys.length) return undefined;
    const exactJson = keys.find((key) => key === 'application/json');
    const json = exactJson || keys.find((key) => key.endsWith('+json'));
    const key = json || keys[0];
    if (!json) warn('non-json-media-type', `No JSON media type was available; using ${key}`, { mediaType: key });
    return { mediaType: key, definition: content[key] };
  }

  const operations = [];
  const usedOperationNames = new Set();
  for (const [pathName, pathItem] of Object.entries(spec.paths)) {
    if (!isPlainObject(pathItem)) continue;
    for (const method of METHODS) {
      const operation = pathItem[method];
      if (!isPlainObject(operation)) continue;
      let baseName = operation.operationId;
      if (typeof baseName !== 'string' || !baseName.trim()) baseName = `${method} ${pathName.replace(/[{}]/g, ' ')}`;
      let operationName = camelCase(baseName);
      let suffix = 2;
      while (usedOperationNames.has(operationName)) operationName = `${camelCase(baseName)}${suffix++}`;
      usedOperationNames.add(operationName);
      const typeName = pascalCase(operationName, 'Operation');
      const parameters = mergeParameters(pathItem, operation);
      const grouped = { path: [], query: [], header: [], cookie: [] };
      for (const parameter of parameters) {
        if (!grouped[parameter.in]) {
          warn('unsupported-parameter-location', `Parameter ${parameter.name} uses unsupported location ${parameter.in}; omitted`, { parameter: parameter.name, in: parameter.in });
          continue;
        }
        if (parameter.in === 'cookie') warn('cookie-parameters-not-serialized', `Cookie parameter ${parameter.name} is typed but not automatically serialized`, { parameter: parameter.name });
        if (parameter.style !== undefined || parameter.explode !== undefined || parameter.allowReserved !== undefined) {
          warn('parameter-serialization-approximated', `Serialization metadata for parameter ${parameter.name} is not fully modeled`, { parameter: parameter.name });
        }
        grouped[parameter.in].push(parameter);
      }

      const requestBodyRef = resolveReference(operation.requestBody, 'requestBody');
      const requestBody = requestBodyRef.value;
      const requestContent = isPlainObject(requestBody) ? preferredContent(requestBody.content) : undefined;
      const requestType = requestContent && isPlainObject(requestContent.definition) && requestContent.definition.schema !== undefined
        ? schemaToType(requestContent.definition.schema, `${operationName}.requestBody`)
        : 'unknown';

      const responses = isPlainObject(operation.responses) ? operation.responses : {};
      const responseEntries = [];
      for (const [status, responseInput] of Object.entries(responses)) {
        const resolved = resolveReference(responseInput, `responses.${status}`);
        const response = resolved.value;
        if (!isPlainObject(response)) continue;
        const content = preferredContent(response.content);
        const type = content && isPlainObject(content.definition) && content.definition.schema !== undefined
          ? schemaToType(content.definition.schema, `${operationName}.responses.${status}`)
          : status === '204' ? 'undefined' : 'unknown';
        responseEntries.push({ status, type, mediaType: content && content.mediaType });
      }
      const success = responseEntries.find((entry) => entry.status === '200') ||
        responseEntries.find((entry) => /^2\d\d$/.test(entry.status)) ||
        responseEntries.find((entry) => entry.status === 'default') ||
        responseEntries[0];
      const successType = success ? success.type : 'unknown';
      if (!responseEntries.length) warn('operation-has-no-typed-response', `Operation ${operationName} has no usable response definitions; response body is unknown`, { operation: operationName });

      operations.push({
        path: pathName,
        method: method.toUpperCase(),
        name: operationName,
        typeName,
        grouped,
        requestBody: isPlainObject(requestBody) ? { required: requestBody.required === true, type: requestType, mediaType: requestContent && requestContent.mediaType } : undefined,
        responses: responseEntries,
        successType
      });
    }
  }

  const lines = [];
  lines.push('/* eslint-disable */');
  lines.push('/**');
  lines.push(' * Generated by contract-toolkit.');
  lines.push(' * This client never performs I/O by itself. Inject a transport implementation.');
  lines.push(' */');
  lines.push('');
  lines.push('export type HttpMethod = \'GET\' | \'PUT\' | \'POST\' | \'DELETE\' | \'OPTIONS\' | \'HEAD\' | \'PATCH\' | \'TRACE\';');
  lines.push('export type Primitive = string | number | boolean | null | undefined;');
  lines.push('export interface ClientRequest {');
  lines.push('  method: HttpMethod;');
  lines.push('  path: string;');
  lines.push('  query?: Record<string, unknown>;');
  lines.push('  headers?: Record<string, string>;');
  lines.push('  body?: unknown;');
  lines.push('  mediaType?: string;');
  lines.push('}');
  lines.push('export interface ClientResponse<T = unknown> {');
  lines.push('  status: number;');
  lines.push('  headers?: Record<string, string>;');
  lines.push('  data: T;');
  lines.push('}');
  lines.push('export type Transport = (request: ClientRequest) => Promise<ClientResponse>;');
  lines.push('export interface ClientOptions {');
  lines.push('  baseUrl?: string;');
  lines.push('  transport?: Transport;');
  lines.push('  defaultHeaders?: Record<string, string>;');
  lines.push('}');
  lines.push('');
  lines.push('function interpolatePath(template: string, values: Record<string, Primitive>): string {');
  lines.push('  return template.replace(/\\{([^/{}]+)\\}/g, (_, name: string) => {');
  lines.push('    const value = values[name];');
  lines.push('    if (value === undefined || value === null) throw new Error(`Missing path parameter: ${name}`);');
  lines.push('    return encodeURIComponent(String(value));');
  lines.push('  });');
  lines.push('}');
  lines.push('');
  if (typeSections.length) {
    lines.push('// Component schema types');
    lines.push(...typeSections);
    lines.push('');
  }

  for (const operation of operations) {
    lines.push(`// Types for ${operation.method} ${operation.path}`);
    for (const location of ['path', 'query', 'header', 'cookie']) {
      const params = operation.grouped[location];
      if (!params.length) continue;
      lines.push(`export interface ${operation.typeName}${pascalCase(location)}Params {`);
      for (const parameter of params) {
        const type = parameter.schema === undefined ? 'unknown' : schemaToType(parameter.schema, `${operation.name}.parameters.${parameter.name}`);
        lines.push(`  ${propertyName(parameter.name)}${parameter.required === true ? '' : '?'}: ${type};`);
      }
      lines.push('}');
    }
    if (operation.requestBody) lines.push(`export type ${operation.typeName}RequestBody = ${operation.requestBody.type};`);
    if (operation.responses.length) {
      lines.push(`export type ${operation.typeName}ResponseBody = ${operation.successType};`);
      lines.push(`export interface ${operation.typeName}Responses {`);
      for (const response of operation.responses) lines.push(`  ${JSON.stringify(response.status)}: ${response.type};`);
      lines.push('}');
    } else {
      lines.push(`export type ${operation.typeName}ResponseBody = unknown;`);
    }
    lines.push('');
  }

  lines.push('export class ApiClient {');
  lines.push('  private readonly options: ClientOptions;');
  lines.push('');
  lines.push('  public constructor(options: ClientOptions = {}) {');
  lines.push('    this.options = options;');
  lines.push('  }');
  lines.push('');
  lines.push('  private async request<T>(request: ClientRequest): Promise<ClientResponse<T>> {');
  lines.push('    if (!this.options.transport) {');
  lines.push('      throw new Error(\'No transport configured. ApiClient deliberately never performs network I/O by itself.\');');
  lines.push('    }');
  lines.push('    return this.options.transport(request) as Promise<ClientResponse<T>>;');
  lines.push('  }');

  for (const operation of operations) {
    const hasPath = operation.grouped.path.length > 0;
    const hasQuery = operation.grouped.query.length > 0;
    const hasHeader = operation.grouped.header.length > 0;
    const hasBody = !!operation.requestBody;
    const args = [];
    if (hasPath) args.push(`pathParams: ${operation.typeName}PathParams`);
    if (hasQuery) args.push(`queryParams?: ${operation.typeName}QueryParams`);
    if (hasHeader) args.push(`headerParams?: ${operation.typeName}HeaderParams`);
    if (hasBody) args.push(`body${operation.requestBody.required ? '' : '?'}: ${operation.typeName}RequestBody`);
    lines.push('');
    lines.push(`  public async ${operation.name}(${args.join(', ')}): Promise<ClientResponse<${operation.typeName}ResponseBody>> {`);
    lines.push(`    return this.request<${operation.typeName}ResponseBody>({`);
    lines.push(`      method: ${JSON.stringify(operation.method)},`);
    if (hasPath) lines.push(`      path: interpolatePath(${JSON.stringify(operation.path)}, pathParams as Record<string, Primitive>),`);
    else lines.push(`      path: ${JSON.stringify(operation.path)},`);
    if (hasQuery) lines.push('      query: { ...(queryParams || {}) },');
    if (hasHeader) lines.push('      headers: { ...(this.options.defaultHeaders || {}), ...(headerParams || {}) as Record<string, string> },');
    else lines.push('      headers: { ...(this.options.defaultHeaders || {}) },');
    if (hasBody) lines.push(`      body,`);
    if (hasBody && operation.requestBody.mediaType) lines.push(`      mediaType: ${JSON.stringify(operation.requestBody.mediaType)},`);
    lines.push('    });');
    lines.push('  }');
  }
  lines.push('}');
  lines.push('');

  let code = lines.join('\n');
  if (warnings.length) {
    const warningComment = warnings.map((warning) => ` * Generator warning [${warning.code}]: ${warning.message}`).join('\n');
    code = code.replace(' */', ` *\n${warningComment}\n */`);
  }
  return { code, warnings, errors, operations: operations.map(({ path, method, name }) => ({ path, method, name })) };
}

function generateTypeScriptClient(spec, options = {}) {
  const detailed = generateTypeScriptClientDetailed(spec, options);
  return options.detailed ? detailed : detailed.code;
}

module.exports = {
  generateTypeScriptClient,
  generateTypeScriptClientDetailed
};

return module.exports;})();
modules.index=(()=>{const module={};
'use strict';

const { compareOpenApiContracts, diffOpenApiContracts, compareOpenApi } = modules.diff;
const { generateTypeScriptClient, generateTypeScriptClientDetailed } = modules.clientGenerator;
const { inferJsonSchema, inferSchema, inferJsonSchemaDetailed } = modules.infer;
const { validateJsonSchema, validate } = modules.validate;
const { generateBoundaryFixtures, generateFixtures, generateBoundaryFixturesDetailed } = modules.fixtures;

module.exports = {
  compareOpenApiContracts,
  diffOpenApiContracts,
  compareOpenApi,
  generateTypeScriptClient,
  generateTypeScriptClientDetailed,
  inferJsonSchema,
  inferSchema,
  inferJsonSchemaDetailed,
  validateJsonSchema,
  validate,
  generateBoundaryFixtures,
  generateFixtures,
  generateBoundaryFixturesDetailed
};

return module.exports;})();
const engine=modules.index;
function parse(raw,fixture=false){
 if(raw.length>400000)throw Error('Limit each document to 400,000 characters.');
 const x=JSON.parse(raw);let nodes=0,refs=0;
 function inspect(v,depth=0,scale=1){
  if(++nodes>25000||depth>48)throw Error('Document is too complex for interactive analysis.');
  if(!v||typeof v!=='object')return;
  if(fixture){
   if(v.minLength>8192||v.maxLength>8192||v.minItems>100||v.maxItems>100)throw Error('Use smaller bounds for boundary examples.');
   scale*=Math.max(1,Number(v.minItems)||1);
   if(scale>1000||scale*v.minLength>100000)throw Error('Combined array sizes are too large.');
  }
  for(const [k,val] of Object.entries(v)){
   if(['__proto__','constructor','prototype'].includes(k))throw Error('Unsupported property name: '+k);
   if(k==='$ref'&&++refs>300)throw Error('Review a smaller set of references.');
   inspect(val,depth+1,scale)
  }
 }
 inspect(x);return x
}
const schema={type:'object',properties:{name:{type:'string',minLength:2,maxLength:24},stars:{type:'integer',minimum:0,maximum:5}},required:['name','stars'],additionalProperties:false};
const api={openapi:'3.0.3',info:{title:'Reviews',version:'1.0.0'},paths:{'/reviews/{id}':{get:{operationId:'getReview',parameters:[{in:'path',required:true,name:'id',schema:{type:'string'}}],responses:{200:{description:'Review',content:{'application/json':{schema}}}}}}}};
const list=[
 ['Contract comparison','Review breaking changes between two OpenAPI 3 JSON documents.','Compare versions',['Original API','Proposed API'],[api,{...api,paths:{}}],(a,b)=>engine.compareOpenApiContracts(a,b)],
 ['TypeScript client','Generate a typed client with an injectable transport and inspect the discovered operations.','Generate client',['OpenAPI 3 JSON'],[api],a=>engine.generateTypeScriptClientDetailed(a)],
 ['Schema inference','Infer a reusable JSON Schema from an array of example payloads.','Infer schema',['Examples as an array'],[[{name:'Ari',stars:5},{name:'Em',notes:['great']}]],a=>{if(!Array.isArray(a)||!a.length)throw Error('Supply an array of examples.');return engine.inferJsonSchemaDetailed(a,{reuse:true})}],
 ['Payload validator','Check nested JSON against a schema and review diagnostics by path.','Validate payload',['Schema','Payload'],[schema,{name:'A',stars:8}],(a,b)=>engine.validateJsonSchema(b,a)],
 ['Boundary fixtures','Build positive and negative cases and compare predicted outcomes with local validation.','Generate cases',['Schema'],[schema],a=>engine.generateBoundaryFixturesDetailed(a,{maxFixtures:40,maxDepth:20})]
];
const pretty=o=>JSON.stringify(o,null,2);
const tools=list.map(([title,description,action,labels,samples,compute],i)=>({id:'contract-'+(i+1),title,description,mount(root,ctx){
 const el=(tag,text='',cls='')=>{const e=document.createElement(tag);e.textContent=text;e.className=cls;return e};
 const btn=(label,fn,c)=>{const b=el('button',label,c);b.type='button';b.onclick=fn;return b};
 const inputs=el('div','','grid'), bar=el('div','','row'),message=el('strong'),results=el('div','','stack'),preview=el('pre');
 const fields=labels.map(label=>{
  const card=el('div','','card'),input=el('textarea');input.rows=9;input.spellcheck=false;input.setAttribute('aria-label',label);
  const load=btn('Load JSON',async()=>{const files=await ctx.files();if(!files.length||!ctx.alive())return;
   if(files.length!==1)return ctx.note('Choose a single JSON file.');
   input.value=files[0].content;clear()});
  input.oninput=clear;card.append(el('strong',label+'  '),load,input);inputs.append(card);return input
 });
 const controls=el('div','','row');
 function clear(){results.replaceChildren();message.textContent='';controls.replaceChildren();preview.textContent='';preview.hidden=true}
 function run(){
  clear();
  try{
   const result=compute(...fields.map(f=>parse(f.value,i===4)));
   const problems=[...(result.errors||[]),...(result.warnings||[]),...(result.unsupported||[])];
   const rows=result.changes||result.operations||result.fixtures||result.diagnostics||[];
   const info=[()=>result.summary.breaking+' breaking of '+rows.length+' changes',()=>rows.length+' operations · Review the generated source before use.',()=> 'Inferred from '+JSON.parse(fields[0].value).length+' payloads',()=>result.valid?(result.complete?'Valid for the supported checks':'No violation found in supported checks'):'Invalid payload',()=>rows.length+' cases · '+rows.filter(v=>v.valid!==v.observedValid).length+' unexpected outcomes'];
   message.textContent=info[i]()+' · '+problems.length+' diagnostics';message.className=problems.length?'warn':'good';
   const text=result.code||pretty(result.schema||result);
   preview.hidden=false;preview.textContent=text.slice(0,80000)+(text.length>80000?'\nPreview truncated. Download for full output.':'');
   controls.append(btn('Copy result',()=>ctx.copy(text)),btn('Download',()=>ctx.download(i===1?'client.ts':'contract-result.json',text)),btn('Append to draft',()=>ctx.put(text)));
   if(problems.length&&i!==3)results.append(el('pre',pretty(problems.slice(0,15)),'warn'));
   if(rows.length){
    const filter=el('input'),cards=el('div','','stack');filter.placeholder='Filter results by path, method or diagnostic';filter.type='search';
    const render=()=>{cards.replaceChildren();const found=rows.filter(x=>JSON.stringify(x).toLowerCase().includes(filter.value.toLowerCase()));
     cards.append(el('small','Showing '+Math.min(100,found.length)+' of '+found.length));
     for(const row of found.slice(0,100)){const detail=el('details');detail.append(el('summary',[row.method,row.path,row.name,row.severity,row.code,row.expected,row.message].filter(Boolean).join(' · ')||'Details'),el('pre',pretty(row)));cards.append(detail)}
    };filter.oninput=render;results.append(filter,cards);render()
   }
  }catch(error){message.textContent=error.message;message.className='bad'}
 }
 bar.append(btn(action,run,'primary'),btn('Load example',()=>{fields.forEach((f,j)=>f.value=pretty(samples[j]));run()}));
 root.append(el('small','Offline subset. Local references only. Review unsupported keywords and diagnostics before relying on a result.'),inputs,bar,message,controls,results,preview);clear()
}}));
window.McLab.register({id:'contract',title:'API contracts',tools,engine});
})();
