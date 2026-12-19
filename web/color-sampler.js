// Both color workflows use one browser picker and keep their own fallback.
window.mcPickColor = async function(onUnsupported) {
  if(!window.EyeDropper){ onUnsupported(); return null; }
  try { return (await new EyeDropper().open()).sRGBHex; }
  catch(error){ if(error.name!=='AbortError')onUnsupported(); return null; }
};
